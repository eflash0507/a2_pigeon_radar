"""Replay PCAP/PCAPNG with the live pipeline and compare frozen raw records.

Repeat --capture and --expected-records in matching order for a batch. Inputs
are read only. EOF is not a game disappearance: no artificial clear/tick runs.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / 'backend'))

from backend.npcap_capture import Npcap
from backend.packet_stream import PacketPipeline
from backend.player_protocol import ProtocolError, decode_player_record, verify_vendor
from backend.player_roster import PlayerRoster, RosterLimitError


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf8')


class Trace:
    def __init__(self):
        self.roster = PlayerRoster()
        self.flows = {}
        self.errors = []
        self.reference_identity_checks = 0
        self.reference_side_checks = 0

    def contacts(self, flow):
        prefix = flow + '/'
        return [
            {key: value for key, value in item.items() if key != 'key'}
            for item in self.roster.snapshot() if item['key'].startswith(prefix)
        ]

    def record(self, flow, opcode, body, timestamp):
        slot = self.flows.setdefault(flow, {
            'record_count': 0,
            'records_digest': hashlib.sha256(),
            'transitions_digest': hashlib.sha256(),
            'counts': Counter(),
            'identities': {},
        })
        wire = bytes.fromhex(opcode)
        slot['record_count'] += 1
        slot['records_digest'].update(wire + len(body).to_bytes(4, 'little') + body)
        try:
            event = decode_player_record(opcode, body)
            if event is None:
                return
            before = self.contacts(flow)
            changed = self.roster.apply(flow, event)
            after = self.contacts(flow)
            kind = event['type']
            slot['counts']['domain_records'] += 1
            if kind == 'upsert':
                slot['counts']['appearances45'] += 1
                before_ids = {row['entityId'] for row in before}
                after_ids = {row['entityId'] for row in after}
                if event['entityId'] in after_ids - before_ids:
                    slot['counts']['additions'] += 1
                elif changed:
                    slot['counts']['updates'] += 1
                else:
                    slot['counts']['unchanged_upserts'] += 1
                slot['identities'][event['entityId']] = {
                    key: value for key, value in event.items() if key != 'type'
                }
            elif kind == 'remove':
                slot['counts']['removals47'] += 1
                slot['counts']['matched_removals' if changed else 'unmatched_removals'] += 1
            elif kind == 'self':
                slot['counts']['own_identity33'] += 1
            elif kind == 'reset':
                slot['counts']['map_preparations21'] += 1
            transition = {'opcode': opcode.upper(), 'event': event,
                          'changed': changed, 'contacts': after}
            slot['transitions_digest'].update(canonical(transition) + b'\n')
            return event
        except (ProtocolError, RosterLimitError, ValueError) as exc:
            if len(self.errors) < 20:
                self.errors.append({'flow': flow, 'opcode': opcode, 'error': str(exc)})
            self.roster.reset(flow, 'protocol_error')
            slot['counts']['errors'] += 1

    def result(self):
        result = {}
        count_names = (
            'domain_records', 'appearances45', 'additions', 'updates',
            'unchanged_upserts', 'removals47', 'matched_removals',
            'unmatched_removals', 'own_identity33', 'map_preparations21', 'errors',
        )
        for flow, slot in self.flows.items():
            result[flow] = {
                'record_count': slot['record_count'],
                'records_sha256': slot['records_digest'].hexdigest(),
                'domain_transitions_sha256': slot['transitions_digest'].hexdigest(),
                'counts': {key: slot['counts'][key] for key in count_names},
                'identities': [value for _, value in sorted(slot['identities'].items())],
                'final_contacts': self.contacts(flow),
            }
        return result


def expected_trace(path):
    trace = Trace()
    streams = []
    with Path(path).open(encoding='utf8') as source:
        for line in source:
            record = json.loads(line)
            stream = record.get('stream', record.get('tcp_stream'))
            if stream not in streams:
                streams.append(stream)
            data = record if 'opcode' in record else record['decoded']
            event = trace.record(
                'stream:' + str(stream), data['opcode'], bytes.fromhex(data['body_hex']),
                record.get('timestamp', record.get('capture_unix_seconds')),
            )
            # Frozen canonical fields are an independent identity reference.
            # Raw-only extractor journals remain accepted but cannot supply it.
            fields = record.get('decoded', {}).get('fields')
            if event and event['type'] in ('upsert', 'self') and fields is not None:
                reference = {
                    'entityId': fields.get('entity_id_raw'),
                    'name': fields.get('character_name'),
                    'factionCode': fields.get('faction_code_raw'),
                    'classCode': fields.get('class_code_raw'),
                }
                if data['opcode'].upper() == '45 36' and fields.get('mask2_raw') == 0x17:
                    # Independent frozen span and original bytes, not the live decoder.
                    raw = bytes.fromhex(data['body_hex'])
                    gender_span = record['decoded']['field_offsets']['gender_code_raw']
                    side_offset = gender_span['offset'] + gender_span['length']
                    side_raw = raw[side_offset]
                    side = side_raw & 7
                    reference['nominalFactionCode'] = reference['factionCode']
                    reference['abyssSideRaw'] = side_raw
                    if side in (1, 2):
                        reference['factionCode'] = side
                    trace.reference_side_checks += 1
                trace.reference_identity_checks += 1
                if any(event[key] != value for key, value in reference.items()):
                    trace.errors.append({
                        'flow': 'stream:' + str(stream),
                        'error': 'identity differs from frozen canonical fields',
                        'event': event, 'reference': reference,
                    })
    return trace, streams


def replay(capture_path, records_path):
    capture_path = Path(capture_path).resolve()
    records_path = Path(records_path).resolve()
    input_hashes = {'capture': sha256(capture_path), 'expected_records': sha256(records_path)}
    expected, streams = expected_trace(records_path)
    actual = Trace()
    aliases = {}
    resets = []
    synchronized = set()

    def record(flow, opcode, body, timestamp):
        if flow not in aliases:
            index = len(aliases)
            aliases[flow] = 'stream:' + str(streams[index]) if index < len(streams) else 'extra:' + str(index)
        actual.record(aliases[flow], opcode, body, timestamp)

    def reset(flow, reason):
        alias = aliases.get(flow)
        if len(resets) < 100:
            resets.append({'flow': alias, 'reason': reason})
        if alias is not None:
            actual.roster.reset(alias, reason)

    pipeline = PacketPipeline(
        on_record=record, on_reset=reset, on_sync=lambda flow: synchronized.add(flow),
    )
    capture = Npcap().open_offline(str(capture_path))
    packets = 0
    read_error = None
    try:
        while True:
            try:
                packet = capture.next_packet()
            except StopIteration:
                break
            if packet is None:
                raise RuntimeError('offline reader returned a live timeout instead of EOF')
            timestamp, payload = packet
            packets += 1
            pipeline.feed(payload, capture.linktype, timestamp)
            pipeline.tick(timestamp)
    except Exception as exc:
        read_error = str(exc)
    finally:
        capture.close()

    # Do not clear the pipeline/roster or advance time beyond the last packet.
    expected_result = expected.result()
    actual_result = actual.result()
    errors = []
    for flow in sorted(set(expected_result) | set(actual_result)):
        want = expected_result.get(flow)
        got = actual_result.get(flow)
        if want is None or got is None:
            errors.append({'flow': flow, 'field': 'missing_or_extra_stream'})
            continue
        for key in want:
            if want[key] != got[key]:
                errors.append({'flow': flow, 'field': key})
    if expected.errors or actual.errors:
        errors.append({'field': 'protocol_errors'})
    if read_error:
        errors.append({'field': 'capture_read', 'error': read_error})
    unchanged = input_hashes == {
        'capture': sha256(capture_path), 'expected_records': sha256(records_path),
    }
    if not unchanged:
        errors.append({'field': 'input_changed'})
    stats = dict(pipeline.stats)
    if stats.get('errors', 0):
        errors.append({'field': 'pipeline_errors', 'count': stats['errors']})
    return {
        'capture': str(capture_path), 'expected_records': str(records_path),
        'input_sha256': input_hashes, 'inputs_unchanged': unchanged,
        'packets_read': packets, 'pipeline_stats': stats,
        'synchronized_flows': len(synchronized), 'transport_resets': resets,
        'flow_mapping': [{'flow': str(flow), 'expected': alias} for flow, alias in aliases.items()],
        'expected': expected_result, 'actual': actual_result,
        'frozen_canonical_identity_checks': expected.reference_identity_checks,
        'frozen_span_side_checks': expected.reference_side_checks,
        'reference_errors': expected.errors,
        'protocol_errors': actual.errors, 'mismatches': errors,
        'passed': not errors,
        'eof_policy': 'Snapshot before artificial stop; no clear or future tick at EOF.',
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--capture', type=Path, action='append', required=True)
    parser.add_argument('--expected-records', type=Path, action='append', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if len(args.capture) != len(args.expected_records):
        parser.error('each --capture needs one --expected-records, in the same order')
    vendor = verify_vendor()
    cases = [replay(capture, records) for capture, records in zip(args.capture, args.expected_records)]
    # Hash loaded modules, not guessed staging paths.
    modules = [sys.modules[name] for name in (
        'backend.player_protocol', 'backend.player_roster',
        'backend.packet_stream', 'backend.npcap_capture',
    )]
    source_hashes = {module.__name__: sha256(module.__file__) for module in modules}
    source_hashes['tools.validate_capture_replay'] = sha256(__file__)
    report = {
        'schemaVersion': 1, 'checkedOn': '2026-12-08', 'vendor': vendor,
        'code_sha256': source_hashes, 'cases': cases,
        'passed': all(case['passed'] for case in cases),
        'scope': 'Same packet pipeline and presence parsers as live; offline supplied captures only.',
        'limits': [
            'Passing replay does not demonstrate current live traffic or graphics/minimap visibility.',
            'Initial presence is partial when the capture starts after player appearances.',
            'Flow aliases are matched to expected stream IDs by first decoded record order.',
        ],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    print(json.dumps({'passed': report['passed'], 'captures': len(cases),
                      'mismatches': [case['mismatches'] for case in cases]}))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
