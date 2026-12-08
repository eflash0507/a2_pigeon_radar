"""Offline, local-only inspection of Aion 2 TCP captures.

No live capture, uploads, game access or modification of the input file.
Wire layout reference: https://avion2.app/protocol/ (community research).
Decoded labels are hypotheses to validate against the recorded game actions.
"""
import argparse
import bisect
import collections
import hashlib
import heapq
import json
from pathlib import Path
import struct
import subprocess


def varint(data, pos=0):
    if type(pos) is not int or pos < 0:
        raise ValueError('invalid varint offset')
    value = 0
    for k in range(5):
        if pos + k >= len(data):
            raise ValueError('incomplete varint')
        b = data[pos + k]
        if k == 4 and b > 0x0F:
            raise ValueError('varint exceeds uint32')
        value |= (b & 127) << (7 * k)
        if b < 128:
            if k and b == 0:
                raise ValueError('non-minimal varint')
            return value, pos + k + 1
    raise ValueError('varint too long')


def assemble_tcp(chunks):
    """Assemble one offline stream without crossing gaps or conflicting bytes.

    Chunks are (raw_sequence, capture_frame_number, receive_time, payload).
    Raw sequence wraparound is deliberately not resolved without a flow epoch.
    Equal overlapping bytes are allowed; disagreement rejects the entire stream.
    Receipt metadata uses the earliest captured copy of each byte range, then
    the latest frame needed for the contiguous prefix. A retransmission must
    neither delay a completed frame nor hide a late missing TCP segment.
    """
    ordered = sorted(chunks)
    data = bytearray()
    gaps, conflicts, included = [], [], []
    duplicates = 0
    base = end = None
    for seq, num, ts, payload in ordered:
        if not payload:
            continue
        if end is None:
            base = end = seq
        if seq > end:
            gaps.append({'frame': num, 'missing': seq - end})
            break
        overlap = min(len(payload), max(0, end - seq))
        if overlap:
            existing = data[seq - base:seq - base + overlap]
            if existing != payload[:overlap]:
                first = next(i for i, (left, right) in enumerate(zip(existing, payload)) if left != right)
                conflicts.append({'frame': num, 'sequence': seq + first,
                                  'overlapping_bytes': overlap})
                break
        included.append((seq, num, ts, payload))
        if overlap == len(payload):
            duplicates += 1
            continue
        data.extend(payload[overlap:])
        end = seq + len(payload)

    ends, origins = [], []
    if included and not conflicts:
        starts = collections.defaultdict(list)
        boundaries = set()
        for unique, (seq, num, ts, payload) in enumerate(included):
            last = seq + len(payload)
            starts[seq].append((num, unique, ts, last))
            boundaries.update((seq, last))
        points = sorted(boundaries)
        active = []
        latest = None
        for index, point in enumerate(points[:-1]):
            for entry in starts.get(point, ()):
                heapq.heappush(active, entry)
            while active and active[0][3] <= point:
                heapq.heappop(active)
            if not active:
                raise ValueError('internal reassembly receipt map has an uncovered range')
            num, _, ts, _ = active[0]
            if latest is None or num > latest[0]:
                latest = (num, ts)
            finish = points[index + 1] - base
            if origins and origins[-1] == latest:
                ends[-1] = finish
            else:
                ends.append(finish)
                origins.append(latest)
    return {'data': bytes(data), 'ends': ends, 'origins': origins,
            'gaps': gaps, 'duplicate_segments': duplicates, 'overlap_conflicts': conflicts}


def lz4_block(data, expected):
    if not 0 < expected <= 1_000_000:
        raise ValueError('invalid LZ4 size')
    out = bytearray()
    p = 0
    while p < len(data):
        token = data[p]
        p += 1
        literal = token >> 4
        if literal == 15:
            while True:
                if p >= len(data):
                    raise ValueError('truncated LZ4 literal length')
                extra = data[p]
                p += 1
                literal += extra
                if extra < 255:
                    break
        if p + literal > len(data) or len(out) + literal > expected:
            raise ValueError('invalid LZ4 literal')
        out.extend(data[p:p + literal])
        p += literal
        if p == len(data):
            break
        if p + 2 > len(data):
            raise ValueError('missing LZ4 offset')
        offset = int.from_bytes(data[p:p + 2], 'little')
        p += 2
        if not 0 < offset <= len(out):
            raise ValueError('invalid LZ4 offset')
        match = (token & 15) + 4
        if (token & 15) == 15:
            while True:
                if p >= len(data):
                    raise ValueError('truncated LZ4 match length')
                extra = data[p]
                p += 1
                match += extra
                if extra < 255:
                    break
        if len(out) + match > expected:
            raise ValueError('LZ4 output overflow')
        for _ in range(match):
            out.append(out[-offset])
    if len(out) != expected:
        raise ValueError('LZ4 size mismatch')
    return bytes(out)


def split_frames(data):
    p = 0
    while p < len(data):
        if data[p] == 0:
            p += 1
            continue
        start = p
        size, q = varint(data, p)
        end = p + size - 4 + (q - p)
        if end > len(data) or end < q + 2:
            raise ValueError(f'frame boundary at {p}: end={end}, total={len(data)}')
        record = data[q:end]
        if 0xF0 <= record[0] <= 0xFE:
            record = record[1:]
        if len(record) < 2:
            raise ValueError('short opcode')
        yield start, end, record
        p = end


def decode_fields(op, body):
    # Conservative prefixes only. No guessed fields or complete combat accounting.
    r = {}
    if op in ('33 36', '45 36'):
        entity, p = varint(body)
        mask = struct.unpack_from('<I', body, p)[0]
        mask2 = body[p + 4]
        p += 5
        r = {'entity': entity, 'mask': mask, 'mask2': mask2}
        if mask2 & 1:
            length = body[p]
            p += 1
            if p + length > len(body):
                raise ValueError('truncated name')
            r['name'] = body[p:p + length].decode('utf-8', errors='strict')
            p += length
            if op == '33 36':
                r['server'] = struct.unpack_from('<H', body, p)[0]
                p += 2
            r['class_code'] = struct.unpack_from('<I', body, p)[0]
            p += 4
            if op == '33 36':
                r['level_candidate'] = struct.unpack_from('<I', body, p + 1)[0]
    elif op == '02 38':
        actor, p = varint(body)
        if body[p] != 0:
            raise ValueError('cast reserved byte is not zero')
        p += 1
        skill = struct.unpack_from('<I', body, p)[0]
        seq, kind = body[p + 4:p + 6]
        target, q = varint(body, p + 6)
        facing = struct.unpack_from('<f', body, q)[0]
        r = {'actor': actor, 'skill': skill, 'sequence': seq,
             'kind': kind, 'target': target, 'facing': facing}
    elif op == '04 38':
        target, p = varint(body)
        switch, p = varint(body, p)
        flag, p = varint(body, p)
        actor, p = varint(body, p)
        skill = struct.unpack_from('<I', body, p)[0]
        r = {'target': target, 'actor': actor, 'skill': skill,
             'switch': switch, 'layout': switch & 15, 'flag': flag}
    elif op == '56 36' and len(body) == 16:
        cp, best = struct.unpack('<QQ', body)
        r = {'combat_power': cp, 'best_combat_power': best}
    elif op == '2a 38':
        entity, p = varint(body)
        if body[p] != 1:
            raise ValueError('buff reserved byte is not one')
        flags = body[p + 1]
        instance, p = varint(body, p + 2)
        abnormal, length, end = struct.unpack_from('<Iqq', body, p)
        caster, p = varint(body, p + 20)
        r = {'entity': entity, 'caster': caster, 'flags': flags,
             'instance': instance, 'effect': abnormal, 'duration_ms': length,
             'end_ms': end}
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('capture', type=Path)
    ap.add_argument('--tshark', required=True)
    ap.add_argument('--output', type=Path, required=True)
    args = ap.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    fields = ['frame.number', 'frame.time_epoch', 'tcp.stream', 'tcp.seq_raw',
              'ip.src', 'tcp.srcport', 'tcp.payload']
    cmd = [args.tshark, '-r', str(args.capture), '-Y', 'tcp.srcport == 13328 && tcp.len > 0', '-T', 'fields']
    for f in fields:
        cmd += ['-e', f]
    output = subprocess.check_output(cmd, text=True, encoding='utf-8')
    groups = collections.defaultdict(list)
    for line in output.splitlines():
        num, ts, stream, seq, ip, port, payload = line.split('\t')
        groups[int(stream)].append((int(seq), int(num), float(ts), bytes.fromhex(payload.replace(':', ''))))
    result = {'source': str(args.capture), 'sha256': hashlib.sha256(args.capture.read_bytes()).hexdigest(),
              'streams': [], 'reassembly_errors': [], 'framing_errors': [], 'decode_errors': [], 'bundle_count': 0,
              'timestamp_note': 'Packet reception of last required TCP byte; bundled records share this time.'}
    events = []

    def consume(record, meta, depth=0):
        if depth > 4:
            raise ValueError('too many bundle levels')
        if record[:2] == b'\xff\xff':
            if depth >= 4:
                raise ValueError('too many bundle levels')
            expected = struct.unpack_from('<I', record, 2)[0]
            unpacked = lz4_block(record[6:], expected)
            result['bundle_count'] += 1
            for _, _, sub in split_frames(unpacked):
                consume(sub, dict(meta, bundle_depth=depth + 1), depth + 1)
        else:
            op = record[:2].hex(' ')
            body = record[2:]
            row = dict(meta, opcode=op, body_bytes=len(body), body_hex=body.hex())
            try:
                row['decoded'] = decode_fields(op, body)
            except (ValueError, IndexError, struct.error) as ex:
                row['decode_error'] = str(ex)
                result['decode_errors'].append({'frame': meta['frame'], 'opcode': op, 'error': str(ex)})
            events.append(row)

    for sid, chunks in groups.items():
        assembled = assemble_tcp(chunks)
        data, ends, origins = assembled['data'], assembled['ends'], assembled['origins']
        result['streams'].append({'id': sid, 'server_bytes': len(data),
                                  'gaps': assembled['gaps'],
                                  'duplicate_segments': assembled['duplicate_segments'],
                                  'overlap_conflicts': assembled['overlap_conflicts']})
        if assembled['overlap_conflicts']:
            result['reassembly_errors'].append({
                'stream': sid, 'error': 'conflicting TCP overlap; stream not decoded',
                'conflicts': assembled['overlap_conflicts'],
            })
            continue
        try:
            for start, finish, record in split_frames(data):
                origin = bisect.bisect_left(ends, finish)
                num, ts = origins[origin]
                consume(bytes(record), {'stream': sid, 'frame': num, 'timestamp': ts, 'stream_offset': start})
        except (ValueError, IndexError, struct.error) as ex:
            result['framing_errors'].append({'stream': sid, 'error': str(ex)})

    counts = collections.Counter(e['opcode'] for e in events)
    result['opcode_counts'] = dict(counts.most_common())
    result['records'] = len(events)
    with (args.output / 'events.jsonl').open('w', encoding='utf-8') as f:
        for e in events:
            f.write(json.dumps(e, ensure_ascii=False) + '\n')
    (args.output / 'summary.json').write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding='utf-8')
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
