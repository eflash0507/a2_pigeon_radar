"""Replay the real service with simulated audio and independent journal admissions.

No live capture, sound, upload or original-file modification. The reference report
supplies the six PCAPNG/journal pairs. Presence validation calls the existing,
unchanged validate_capture_replay.replay function and writes a new report.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import statistics
import struct
import sys
import wave

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))
sys.path.insert(0, str(ROOT))

import validate_capture_replay as presence
import radar_service as service_module
from npcap_capture import Npcap
from packet_stream import PacketPipeline
from player_protocol import verify_vendor

EXPECTED_FLAGS = 0x20003  # SND_FILENAME | SND_ASYNC | SND_NODEFAULT.
# Independent approved policy; never derive the expected mapping from service.
SOUND_POLICY = {
    1: {'filename': 'ely_appearance.wav', 'frequency_hz': 1100, 'tone_ms': 90,
        'tone_count': 2, 'silence_ms': 60, 'duration_ms': 240},
    2: {'filename': 'asmo_appearance.wav', 'frequency_hz': 550, 'tone_ms': 160,
        'tone_count': 1, 'silence_ms': 0, 'duration_ms': 160},
}
ALERT_OUTPUT = ROOT / 'docs/validation/faction_sound_alert_replay_results.json'
PRESENCE_OUTPUT = ROOT / 'docs/validation/faction_sound_presence_replay_results.json'


def normalized_sound_path(value):
    if not isinstance(value, str) or not Path(value).is_absolute():
        raise ValueError('sound must be an absolute file path')
    path = Path(value).resolve(strict=True)
    if not path.is_file():
        raise ValueError('sound path is not a regular file')
    return os.path.normcase(os.path.normpath(str(path)))


def expected_sound(faction):
    return normalized_sound_path(str(ROOT / 'backend/sounds' / SOUND_POLICY[faction]['filename']))


def _tone_measurements(samples, rate):
    """Independent waveform measurements, not regeneration of the producer."""
    peak = max(abs(value) for value in samples)
    margin = round(rate * 0.008)
    crossings = []
    for index in range(margin, len(samples) - margin - 1):
        left, right = samples[index:index+2]
        if left <= 0 < right:
            crossings.append(index - left / (right - left))
    frequency = ((len(crossings)-1) * rate / (crossings[-1]-crossings[0])
                 if len(crossings) >= 3 else None)

    def fade_estimate(values):
        estimates = []
        for index in range(1, min(len(values)-1, round(rate * 0.008))):
            value = abs(values[index])
            if value >= abs(values[index-1]) and value > abs(values[index+1]):
                ratio = value / peak if peak else 0
                if 0.2 < ratio < 0.85:
                    estimates.append(index / ratio / rate * 1000)
        return statistics.median(estimates) if estimates else None

    return {'samples': len(samples), 'duration_ms': len(samples) / rate * 1000,
            'frequency_hz_estimate': frequency, 'positive_zero_crossings': len(crossings),
            'peak_fraction_of_32767': peak / 32767,
            'fade_in_ms_estimate': fade_estimate(samples),
            'fade_out_ms_estimate': fade_estimate(list(reversed(samples)))}


def inspect_sound_assets():
    assets = {}
    for faction, policy in SOUND_POLICY.items():
        path = Path(expected_sound(faction))
        if path.stat().st_size > 262144:
            raise ValueError('sound asset exceeds the validation size bound')
        with wave.open(str(path), 'rb') as source:
            channels, width, rate, count, compression, _ = source.getparams()
            payload = source.readframes(count)
        if (channels, width, rate, compression) != (1, 2, 22050, 'NONE'):
            raise ValueError('sound must be mono PCM16 at 22050 Hz: ' + path.name)
        if count <= 0 or len(payload) != count * 2:
            raise ValueError('truncated or empty sound asset')
        samples = struct.unpack('<' + str(count) + 'h', payload)
        silence = []
        start = None
        for index, value in enumerate((*samples, 1)):
            if value == 0 and start is None:
                start = index
            elif value != 0 and start is not None:
                if index - start >= round(rate * 0.010):
                    silence.append((start, index))
                start = None
        spans, begin = [], 0
        for left, right in silence:
            spans.append((begin, left))
            begin = right
        spans.append((begin, count))
        tones = [_tone_measurements(samples[left:right], rate) for left, right in spans if right > left]
        duration = count / rate * 1000
        one_sample_ms = 1000 / rate
        frequency_ok = all(tone['frequency_hz_estimate'] is not None and
                           abs(tone['frequency_hz_estimate'] - policy['frequency_hz']) <= 2 for tone in tones)
        fades_ok = all(tone[key] is not None and 4 <= tone[key] <= 6
                       for tone in tones for key in ('fade_in_ms_estimate', 'fade_out_ms_estimate'))
        checks = {
            'format': True,
            'total_duration_within_one_sample': abs(duration-policy['duration_ms']) <= one_sample_ms + 1e-9,
            'tone_count': len(tones) == policy['tone_count'],
            'tone_durations_within_three_samples': all(abs(tone['duration_ms']-policy['tone_ms']) <= 3*one_sample_ms for tone in tones),
            'silence_count': len(silence) == policy['tone_count']-1,
            'silence_duration_within_four_samples': all(abs((right-left)/rate*1000-policy['silence_ms']) <= 4*one_sample_ms for left, right in silence),
            'frequency_within_two_hz': frequency_ok,
            'peak_approximately_18_percent': all(0.179 <= tone['peak_fraction_of_32767'] <= 0.1801 for tone in tones),
            'five_ms_fades_estimated_within_one_ms': fades_ok,
            'zero_endpoints': samples[0] == 0 and samples[-1] == 0,
        }
        assets[str(faction)] = {
            'path': str(path), 'sha256': presence.sha256(path), 'file_bytes': path.stat().st_size,
            'channels': channels, 'sample_width_bytes': width, 'sample_rate_hz': rate,
            'frame_count': count, 'compression': compression, 'duration_ms': duration,
            'expected_policy': policy, 'tones': tones,
            'silent_spans_samples': [list(span) for span in silence],
            'silent_spans_ms': [(right-left)/rate*1000 for left, right in silence],
            'checks': checks, 'passed': all(checks.values()),
        }
    expected_mapping = {faction: expected_sound(faction) for faction in SOUND_POLICY}
    actual_mapping = {faction: normalized_sound_path(path)
                      for faction, path in service_module.ALERT_SOUNDS.items()}
    checks = {'two_distinct_assets': assets['1']['sha256'] != assets['2']['sha256'],
              'service_mapping_matches_independent_policy': actual_mapping == expected_mapping,
              'service_flags_match_independent_policy': service_module.ALERT_FLAGS == EXPECTED_FLAGS}
    return {'assets': assets, 'expected_mapping': expected_mapping, 'actual_mapping': actual_mapping,
            'expected_flags': EXPECTED_FLAGS, 'actual_flags': service_module.ALERT_FLAGS, 'checks': checks,
            'measurement_method': 'stdlib wave/struct; zero runs >=10ms locate the internal gap; plateau positive zero-crossings estimate pitch; local-peak envelope slopes estimate fades.',
            'tolerances': 'Total duration +/-1 sample, tone +/-3 samples, internal silence +/-4 samples (zero endpoints included); pitch +/-2Hz; fade estimate +/-1ms.',
            'passed': all(checks.values()) and all(asset['passed'] for asset in assets.values())}


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')


def wire_digest_update(digest, opcode, body):
    digest.update(bytes.fromhex(opcode) + len(body).to_bytes(4, 'little') + body)


def entity_prefix(body):
    """Independent, strict uint32 ULEB reader, not the application decoder."""
    value = 0
    for offset in range(5):
        if offset >= len(body):
            raise ValueError('truncated entity identifier')
        byte = body[offset]
        if offset == 4 and byte > 15:
            raise ValueError('entity identifier overflow')
        value |= (byte & 127) << (offset * 7)
        if byte < 128:
            if (offset and byte == 0) or not value:
                raise ValueError('noncanonical or zero entity identifier')
            return value, offset + 1
    raise ValueError('unterminated entity identifier')


def removal_entity(body):
    entity, offset = entity_prefix(body)
    if len(body) != offset + 2 or body[offset + 1] >= 128:
        raise ValueError('unreviewed player removal variant')
    return entity


def reference_admissions(path):
    """Expected decisions use frozen fields + an independent presence set.

    This function never calls PlayerRoster, RadarService, decode_player_record,
    or an audio callback. Only 33/45 identities, 47 removals and 21 resets affect
    the set. Unknown factions occupy it but do not produce expected alerts.
    """
    streams, indices, states, wire = [], {}, {}, {}
    alerts, counts, errors = [], Counter(), []
    with Path(path).open(encoding='utf-8') as source:
        for record_index, line in enumerate(source):
            row = json.loads(line)
            stream = row.get('tcp_stream', row.get('stream'))
            flow = 'stream:' + str(stream)
            if flow not in indices:
                streams.append(flow)
                indices[flow] = []
                wire[flow] = hashlib.sha256()
            stream_index = len(indices[flow])
            indices[flow].append(record_index)
            decoded = row if 'opcode' in row else row['decoded']
            opcode, body = decoded['opcode'].upper(), bytes.fromhex(decoded['body_hex'])
            wire_digest_update(wire[flow], opcode, body)
            counts['records'] += 1
            if opcode not in ('33 36', '45 36', '47 36', '21 36'):
                continue
            state = states.setdefault(flow, {'players': {}, 'self': None, 'removed': set()})
            try:
                if opcode == '21 36':
                    if decoded.get('decode_status') != 'decoded' or 'target_map_id' not in decoded.get('fields', {}):
                        raise ValueError('map preparation lacks a frozen validated layout')
                    states.pop(flow)
                    counts['context_resets21'] += 1
                    continue
                if opcode == '47 36':
                    entity = removal_entity(body)
                    if entity in state['players']:
                        state['players'].pop(entity)
                        state['removed'].add(entity)
                        counts['matched_removals47'] += 1
                    else:
                        counts['unmatched_removals47'] += 1
                    continue
                fields = decoded.get('fields', {})
                entity = fields.get('entity_id_raw')
                identity = {
                    'entity_id': entity, 'name': fields.get('character_name'),
                    'faction_code': fields.get('faction_code_raw'),
                    'class_code': fields.get('class_code_raw'),
                }
                if decoded.get('decode_status') not in ('decoded', 'partial') or entity != entity_prefix(body)[0]:
                    raise ValueError('identity lacks a frozen validated entity prefix')
                if not isinstance(identity['name'], str) or not identity['name']:
                    raise ValueError('identity lacks a frozen name')
                if type(identity['faction_code']) is not int or type(identity['class_code']) is not int:
                    raise ValueError('identity lacks frozen faction/class fields')
                counts['frozen_identity_checks'] += 1
                if opcode == '33 36':
                    if state['self'] is not None and state['self'] != entity:
                        state = {'players': {}, 'self': None, 'removed': set()}
                        states[flow] = state
                    state['self'] = entity
                    state['players'].pop(entity, None)
                    counts['self_identities33'] += 1
                    continue
                if state['self'] == entity:
                    counts['excluded_self45'] += 1
                    continue
                absent = entity not in state['players']
                state['players'][entity] = identity
                if not absent:
                    counts['existing_contact_updates45'] += 1
                    continue
                counts['new_admissions45'] += 1
                if identity['faction_code'] not in (1, 2):
                    counts['unknown_faction_admissions45'] += 1
                    continue
                alerts.append({
                    'order': len(alerts) + 1, 'flow': flow,
                    'record_index': record_index, 'stream_record_index': stream_index,
                    'opcode': opcode, **identity,
                    'return_after_47': entity in state['removed'],
                    'sound': expected_sound(identity['faction_code']), 'flags': EXPECTED_FLAGS,
                })
                state['removed'].discard(entity)
            except (ValueError, KeyError) as error:
                if len(errors) < 30:
                    errors.append({'flow': flow, 'record_index': record_index,
                                   'opcode': opcode, 'error': str(error)})
    return {
        'streams': streams, 'record_indices': indices,
        'wire': {flow: {'record_count': len(indices[flow]), 'records_sha256': digest.hexdigest()}
                 for flow, digest in wire.items()},
        'alerts': alerts, 'counts': dict(counts), 'errors': errors,
    }


def alert_counts(alerts):
    factions = Counter(item['faction_code'] for item in alerts)
    returns = Counter(item['faction_code'] for item in alerts if item['return_after_47'])
    return {'total': len(alerts), 'elyos': factions[1], 'asmodian': factions[2],
            'returns_after_47': sum(returns.values()),
            'elyos_returns_after_47': returns[1], 'asmodian_returns_after_47': returns[2]}


def replay_sound(capture_path, records_path):
    capture_path, records_path = Path(capture_path).resolve(), Path(records_path).resolve()
    before = {'capture': presence.sha256(capture_path), 'expected_records': presence.sha256(records_path)}
    expected = reference_admissions(records_path)
    aliases, actual_wire, actual_indices = {}, {}, Counter()
    alerts, cancellations, resets, failures = [], [], [], []
    removed = set()
    current = None
    output_counts = Counter()
    status_errors = []

    def emit(message):
        output_counts[message['type']] += 1
        if message.get('status') == 'error' and len(status_errors) < 30:
            status_errors.append(message.get('code'))

    def play_sound(sound, flags):
        context = dict(current or {})
        if sound is None:
            cancellations.append({'context': context, 'sound': None, 'flags': flags})
            if flags != 0:
                failures.append({'field': 'invalid_cancellation_flags'})
            return
        if context.get('opcode') != '45 36':
            failures.append({'field': 'audio_outside_player_appearance', 'context': context})
        entity = context.get('entity_id')
        contacts = [item for item in service.roster.snapshot()
                    if item['entityId'] == entity and item['key'].startswith(context.get('native_flow', '') + '/')]
        contact = contacts[0] if len(contacts) == 1 else {}
        if not contact:
            failures.append({'field': 'audio_without_admitted_contact', 'context': context})
        try:
            sound = normalized_sound_path(sound)
        except (ValueError, OSError) as error:
            failures.append({'field': 'invalid_sound_file', 'error': str(error)})
        alerts.append({
            'order': len(alerts) + 1, 'flow': context.get('flow'),
            'record_index': context.get('record_index'),
            'stream_record_index': context.get('stream_record_index'),
            'opcode': context.get('opcode'), 'entity_id': entity,
            'name': contact.get('name'), 'faction_code': contact.get('factionCode'),
            'class_code': contact.get('classCode'),
            'return_after_47': (context.get('native_flow'), entity) in removed,
            'sound': sound, 'flags': flags,
        })

    service = service_module.RadarService(emit=emit, play_sound=play_sound)
    if not service.check_integrity():
        raise RuntimeError('service vendor integrity check failed')

    def record(flow, opcode, body, timestamp):
        nonlocal current
        if flow not in aliases:
            index = len(aliases)
            aliases[flow] = expected['streams'][index] if index < len(expected['streams']) else 'extra:' + str(index)
        alias = aliases[flow]
        stream_index = actual_indices[alias]
        actual_indices[alias] += 1
        digest = actual_wire.setdefault(alias, hashlib.sha256())
        wire_digest_update(digest, opcode, body)
        reference_indices = expected['record_indices'].get(alias, [])
        original_index = reference_indices[stream_index] if stream_index < len(reference_indices) else None
        entity = None
        if opcode in ('33 36', '45 36', '47 36'):
            try:
                entity = entity_prefix(body)[0]
            except ValueError:
                pass
        current = {'native_flow': flow, 'flow': alias, 'opcode': opcode,
                   'record_index': original_index, 'stream_record_index': stream_index,
                   'entity_id': entity, 'timestamp': timestamp}
        prior = service.roster.contains(flow, entity) if entity is not None else False
        service._record(flow, opcode, body, timestamp)
        if opcode == '47 36' and prior and not service.roster.contains(flow, entity):
            removed.add((flow, entity))
        elif opcode == '45 36' and not prior and service.roster.contains(flow, entity):
            removed.discard((flow, entity))
        elif opcode == '21 36':
            removed.difference_update(item for item in list(removed) if item[0] == flow)
        current = None

    def reset(flow, reason):
        nonlocal current
        current = {'native_flow': flow, 'flow': aliases.get(flow), 'transport_reset': reason}
        resets.append(dict(current))
        service._reset(flow, reason)
        removed.difference_update(item for item in list(removed) if item[0] == flow)
        current = None

    pipeline = PacketPipeline(on_record=record, on_reset=reset,
                              on_sync=lambda _: service.status('capturing'))
    library = Npcap()
    capture = None
    packets = 0
    try:
        capture = library.open_offline(capture_path)
        while True:
            try:
                item = capture.next_packet()
            except StopIteration:
                break
            if item is None:
                raise RuntimeError('unexpected offline timeout')
            timestamp, payload = item
            packets += 1
            if packets > 2_000_000:
                raise RuntimeError('replay packet bound exceeded')
            pipeline.feed(payload, capture.linktype, timestamp)
            pipeline.tick(timestamp)
    except Exception as error:
        failures.append({'field': 'replay_exception', 'error': str(error)})
    finally:
        if capture is not None:
            capture.close()
        library.close()
    # No service.stop/close, pipeline.clear or future tick: EOF is not removal.
    # This injected service has no worker, audio handle or capture-library owner.
    wire = {flow: {'record_count': actual_indices[flow], 'records_sha256': digest.hexdigest()}
            for flow, digest in actual_wire.items()}
    if wire != expected['wire']:
        failures.append({'field': 'raw_records_count_or_order_or_bytes'})
    if alerts != expected['alerts']:
        for index in range(max(len(alerts), len(expected['alerts']))):
            want = expected['alerts'][index] if index < len(expected['alerts']) else None
            got = alerts[index] if index < len(alerts) else None
            if want != got and len(failures) < 30:
                failures.append({'field': 'ordered_audio_request', 'index': index,
                                 'expected': want, 'actual': got})
    if expected['errors']:
        failures.append({'field': 'independent_reference_errors'})
    if status_errors:
        failures.append({'field': 'service_errors', 'codes': status_errors})
    if pipeline.stats['errors']:
        failures.append({'field': 'pipeline_errors', 'count': pipeline.stats['errors']})
    unchanged = before == {'capture': presence.sha256(capture_path),
                           'expected_records': presence.sha256(records_path)}
    if not unchanged:
        failures.append({'field': 'input_changed'})
    return {
        'capture': str(capture_path), 'expected_records': str(records_path),
        'input_sha256': before, 'inputs_unchanged': unchanged, 'packets_read': packets,
        'expected_counts': alert_counts(expected['alerts']), 'actual_counts': alert_counts(alerts),
        'expected_requests': expected['alerts'], 'actual_requests': alerts,
        'expected_requests_sha256': hashlib.sha256(canonical(expected['alerts'])).hexdigest(),
        'actual_requests_sha256': hashlib.sha256(canonical(alerts)).hexdigest(),
        'reference_method': 'Independent frozen canonical fields33/45, strict ULEB+2-byte47, validated21; no application roster/decoder/audio decisions.',
        'reference_counts': expected['counts'], 'reference_errors': expected['errors'],
        'expected_wire': expected['wire'], 'actual_wire': wire,
        'flow_mapping': [{'flow': flow, 'expected': alias} for flow, alias in aliases.items()],
        'pipeline_stats': dict(pipeline.stats), 'transport_resets': resets,
        'cancellations': cancellations, 'cancellation_count': len(cancellations),
        'service_output_counts': dict(output_counts), 'service_error_codes': status_errors,
        'final_contact_count_before_stop': len(service.roster.snapshot()),
        'mismatches': failures, 'passed': not failures,
        'eof_policy': 'Before artificial stop; no clear, close-service or future tick at EOF.',
    }


def write_report(path, report):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reference-report', type=Path, default=ROOT / 'docs/validation/grouped_list_replay_results.json')
    parser.add_argument('--output', type=Path, default=ALERT_OUTPUT)
    parser.add_argument('--presence-output', type=Path, default=PRESENCE_OUTPUT)
    args = parser.parse_args()
    baseline = json.loads(args.reference_report.read_text(encoding='utf-8'))
    if not baseline.get('passed') or len(baseline.get('cases', [])) != 6:
        parser.error('a passing six-capture reference report is required')
    outputs = {args.output.resolve(), args.presence_output.resolve()}
    approved_outputs = {ALERT_OUTPUT.resolve(), PRESENCE_OUTPUT.resolve()}
    if args.output.resolve() != ALERT_OUTPUT.resolve() or args.presence_output.resolve() != PRESENCE_OUTPUT.resolve():
        parser.error('this revision writes only the two approved faction_sound_*_replay_results.json reports')
    historical = {path.resolve() for path in (ROOT / 'docs/validation').rglob('*.json')
                  if path.resolve() not in approved_outputs}
    inputs = {args.reference_report.resolve()}
    pairs = [(Path(case['capture']), Path(case['expected_records'])) for case in baseline['cases']]
    for pair in pairs:
        inputs.update(path.resolve() for path in pair)
    assets_before = inspect_sound_assets()
    inputs.update(Path(item['path']).resolve() for item in assets_before['assets'].values())
    if len(outputs) != 2 or outputs & (inputs | historical):
        parser.error('outputs must be distinct and cannot overwrite inputs/historical reports')
    evidence = {str(path): presence.sha256(path) for path in sorted(inputs | historical)}
    vendor_before = verify_vendor()
    module_names = ('radar_service', 'player_roster', 'player_protocol', 'packet_stream', 'npcap_capture')
    source_paths = {name: Path(sys.modules[name].__file__) for name in module_names}
    source_paths.update({'tools.validate_sound_replay': Path(__file__),
                         'tools.validate_capture_replay': Path(presence.__file__)})
    code_before = {name: presence.sha256(path) for name, path in source_paths.items()}
    sound_cases, presence_cases = [], []
    for capture, records in pairs:
        sound_cases.append(replay_sound(capture, records))
        presence_cases.append(presence.replay(capture, records))
    evidence_unchanged = all(presence.sha256(path) == digest for path, digest in evidence.items())
    code_unchanged = code_before == {name: presence.sha256(path) for name, path in source_paths.items()}
    vendor_after = verify_vendor()
    assets_after = inspect_sound_assets()
    common = {'schemaVersion': 1, 'checkedOn': '2026-12-08', 'vendor': vendor_after,
              'code_sha256': code_before, 'code_unchanged_during_replay': code_unchanged,
              'reference_report': str(args.reference_report.resolve()),
              'input_and_history_sha256': evidence, 'inputs_and_history_unchanged': evidence_unchanged,
              'vendor_unchanged': vendor_before == vendor_after,
              'sound_assets': assets_after,
              'sound_assets_unchanged': assets_before == assets_after}
    total = Counter()
    for case in sound_cases:
        total.update(case['actual_counts'])
    target = {'total': 23, 'elyos': 8, 'asmodian': 15, 'returns_after_47': 6,
              'elyos_returns_after_47': 3, 'asmodian_returns_after_47': 3}
    stable = (evidence_unchanged and code_unchanged and vendor_before == vendor_after
              and assets_before == assets_after and assets_after['passed'])
    sound_report = {**common, 'cases': sound_cases, 'totals': dict(total),
                    'approved_six_capture_expectations': target, 'totals_match_plan': dict(total) == target,
                    'passed': stable and all(case['passed'] for case in sound_cases) and dict(total) == target,
                    'scope': 'Real RadarService record/reset path, offline Npcap/PacketPipeline, injected audio collector; no real sound.',
                    'limits': [
                        'Requests are simulated. No claim that Windows audio played or was heard.',
                        'Rapid faction-file requests can replace each other under SND_ASYNC; counts are not complete audible sounds.',
                        'The supplied captures contain no still-present duplicate45; synthetic service tests cover that branch.',
                        'The reference is independent of the application roster and audio decisions, but relies on frozen community-decoded identity fields.',
                        'Flow aliases follow first decoded record order, as in the existing presence replay.',
                        'Cancellation calls are logged with their context; EOF creates no artificial cancellation.',
                    ]}
    presence_report = {**common, 'cases': presence_cases,
                       'passed': stable and all(case['passed'] for case in presence_cases),
                       'scope': 'Unchanged validate_capture_replay.replay called for the audio extension; historical reports preserved.',
                       'limits': ['Offline agreement does not prove live visibility, minimap timing, or audible output.']}
    write_report(args.output, sound_report)
    write_report(args.presence_output, presence_report)
    result = {'sound_passed': sound_report['passed'], 'presence_passed': presence_report['passed'],
              'totals': dict(total), 'captures': len(sound_cases),
              'records': sum(case['reference_counts']['records'] for case in sound_cases),
              'packets': sum(case['packets_read'] for case in sound_cases),
              'sound_assets_passed': assets_after['passed'],
              'mismatches': [case['mismatches'] for case in sound_cases]}
    print(json.dumps(result, ensure_ascii=True))
    return 0 if sound_report['passed'] and presence_report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
