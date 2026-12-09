"""Seven offline captures plus three mute combinations, with simulated audio.

Uses the historical sound validator as a read-only library, never its main().
Expected alerts come from frozen journal fields, independently of the service.
Only a new report is written; existing output and historical files are refused.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'tools'), str(ROOT / 'backend'), str(ROOT)]
import validate_sound_replay as sound
import validate_capture_replay as presence

DOMAIN_OPCODES = {'33 36', '45 36', '47 36', '21 36'}


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def digest(value):
    return hashlib.sha256(sound.canonical(value)).hexdigest()


def replay(capture_path, records_path, *, settings=None):
    expected = sound.reference_admissions(records_path)
    if expected['errors']:
        raise ValueError('Frozen admission reference contains errors')
    enabled = settings or {1: True, 2: True}
    wanted = [dict(row, order=index + 1) for index, row in enumerate(
        row for row in expected['alerts'] if enabled[row['faction_code']])]
    aliases, wire, indices = {}, {}, Counter()
    alerts, cancellations, resets, failures, acknowledgements = [], [], [], [], []
    removed, output_counts = set(), Counter()
    transition_digest = hashlib.sha256()
    current = None
    transitions = 0

    def fail(field, **details):
        if len(failures) < 30:
            failures.append({'field': field, **details})

    def snapshot():
        rows = []
        for item in service.roster.snapshot():
            row = dict(item)
            flow, epoch, entity = row['key'].rsplit('/', 2)
            row['key'] = '/'.join((aliases.get(flow, flow), epoch, entity))
            rows.append(row)
        return rows

    def record_transition(context):
        nonlocal transitions
        transition_digest.update(sound.canonical({'context': context, 'contacts': snapshot()}) + b'\n')
        transitions += 1

    def emit(message):
        output_counts[message['type']] += 1
        if message.get('status') == 'error':
            fail('service_error', code=message.get('code'))
        if message['type'] == 'sound_settings':
            acknowledgements.append(dict(message))

    def play_sound(path, flags):
        context = dict(current or {})
        if path is None:
            cancellations.append({'context': context, 'flags': flags})
            if flags != 0:
                fail('invalid_cancellation_flags')
            return
        if context.get('opcode') != '45 36':
            fail('audio_outside_appearance', context=context)
        contacts = [row for row in service.roster.snapshot()
                    if row['entityId'] == context.get('entity_id') and
                    row['key'].startswith(context.get('native_flow', '') + '/')]
        contact = contacts[0] if len(contacts) == 1 else {}
        if not contact:
            fail('audio_without_admitted_contact', context=context)
        try:
            path = sound.normalized_sound_path(path)
        except (ValueError, OSError):
            fail('invalid_sound_file')
        alerts.append({
            'order': len(alerts) + 1, 'flow': context.get('flow'),
            'record_index': context.get('record_index'),
            'stream_record_index': context.get('stream_record_index'),
            'opcode': context.get('opcode'), 'entity_id': context.get('entity_id'),
            'name': contact.get('name'), 'faction_code': contact.get('factionCode'),
            'class_code': contact.get('classCode'),
            'return_after_47': (context.get('native_flow'), context.get('entity_id')) in removed,
            'sound': path, 'flags': flags,
        })

    service = sound.service_module.RadarService(emit=emit, play_sound=play_sound)
    if not service.check_integrity():
        raise RuntimeError('Vendor integrity check failed')
    if settings is not None:
        command = {'command': 'sound_settings', 'elyEnabled': settings[1], 'asmoEnabled': settings[2]}
        service.command(command)
        expected_ack = {'type': 'sound_settings', 'elyEnabled': settings[1], 'asmoEnabled': settings[2]}
        if acknowledgements != [expected_ack]:
            fail('settings_ack', expected=expected_ack, actual=acknowledgements)
        if alerts:
            fail('settings_change_replayed_audio')

    def record(flow, opcode, body, timestamp):
        nonlocal current
        if flow not in aliases:
            index = len(aliases)
            aliases[flow] = expected['streams'][index] if index < len(expected['streams']) else 'extra:' + str(index)
        alias = aliases[flow]
        stream_index = indices[alias]
        indices[alias] += 1
        sound.wire_digest_update(wire.setdefault(alias, hashlib.sha256()), opcode, body)
        source_indices = expected['record_indices'].get(alias, [])
        original_index = source_indices[stream_index] if stream_index < len(source_indices) else None
        entity = None
        if opcode in ('33 36', '45 36', '47 36'):
            try:
                entity = sound.entity_prefix(body)[0]
            except ValueError:
                pass
        current = {'native_flow': flow, 'flow': alias, 'opcode': opcode,
                   'record_index': original_index, 'stream_record_index': stream_index,
                   'entity_id': entity, 'timestamp': timestamp}
        prior = service.roster.contains(flow, entity) if entity is not None else False
        service._record(flow, opcode, body, timestamp)
        if opcode in DOMAIN_OPCODES:
            record_transition({key: value for key, value in current.items() if key != 'native_flow'})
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
        resets.append({key: value for key, value in current.items() if key != 'native_flow'})
        service._reset(flow, reason)
        record_transition(resets[-1])
        removed.difference_update(item for item in list(removed) if item[0] == flow)
        current = None

    pipeline = sound.PacketPipeline(on_record=record, on_reset=reset,
                                    on_sync=lambda _: service.status('capturing'))
    library, capture, packets = sound.Npcap(), None, 0
    try:
        capture = library.open_offline(capture_path)
        while True:
            try:
                packet = capture.next_packet()
            except StopIteration:
                break
            if packet is None:
                raise RuntimeError('Unexpected offline timeout')
            timestamp, payload = packet
            packets += 1
            if packets > 2_000_000:
                raise RuntimeError('Replay packet bound exceeded')
            pipeline.feed(payload, capture.linktype, timestamp)
            pipeline.tick(timestamp)
    except Exception as error:
        fail('replay_exception', error=str(error))
    finally:
        if capture is not None:
            capture.close()
        library.close()
    # EOF is not an event: no service.close(), clear(), or future tick.
    actual_wire = {flow: {'record_count': indices[flow], 'records_sha256': value.hexdigest()}
                   for flow, value in wire.items()}
    if actual_wire != expected['wire']:
        fail('raw_record_order_or_bytes')
    if alerts != wanted:
        fail('filtered_ordered_audio', expected_sha256=digest(wanted), actual_sha256=digest(alerts))
    if pipeline.stats['errors']:
        fail('pipeline_errors', count=pipeline.stats['errors'])
    final = snapshot()
    contacts_by_flow = {alias: [] for alias in aliases.values()}
    for row in final:
        alias = row['key'].rsplit('/', 2)[0]
        contacts_by_flow.setdefault(alias, []).append({key: value for key, value in row.items() if key != 'key'})
    return {
        'settings': {'elyEnabled': enabled[1], 'asmoEnabled': enabled[2]},
        'defaults_used_without_command': settings is None,
        'settings_acknowledgements': acknowledgements,
        'capture': str(capture_path), 'expected_records': str(records_path),
        'packets_read': packets, 'pipeline_stats': dict(pipeline.stats),
        'actual_wire': actual_wire, 'expected_wire': expected['wire'],
        'expected_requests': wanted, 'actual_requests': alerts,
        'expected_counts': sound.alert_counts(wanted), 'actual_counts': sound.alert_counts(alerts),
        'actual_requests_sha256': digest(alerts), 'expected_requests_sha256': digest(wanted),
        'service_domain_transitions': transitions, 'service_domain_transitions_sha256': transition_digest.hexdigest(),
        'final_contacts': final, 'final_contacts_by_flow': contacts_by_flow,
        'transport_resets': resets, 'cancellations': cancellations,
        'service_output_counts': dict(output_counts), 'mismatches': failures, 'passed': not failures,
        'reference_method': 'Read-only historical helper: frozen identity fields, independent presence set, strict removal prefix; faction filter and new contiguous audio order applied afterwards.',
        'eof_policy': 'Before artificial stop; no clear, close-service or future tick at EOF.',
    }


def validate(historical_path, abyss_path, output):
    output = output.resolve()
    if output.exists():
        raise RuntimeError('Output exists; no historical or prior report may be overwritten.')
    historical, fixed = read(historical_path), read(abyss_path)
    if not historical['passed'] or len(historical['cases']) != 6 or not fixed['passed'] or len(fixed['cases']) != 7:
        raise ValueError('Expected six historical captures and the passing seven-capture fix reference.')
    pairs = [(Path(case['capture']).resolve(), Path(case['expected_records']).resolve()) for case in historical['cases']]
    pairs.append((Path(fixed['cases'][-1]['capture']).resolve(), Path(fixed['cases'][-1]['expected_records']).resolve()))
    frozen_by_capture = {Path(case['capture']).resolve(): case for case in fixed['cases']}
    if set(frozen_by_capture) != {capture for capture, _ in pairs}:
        raise ValueError('Reference capture sets differ')
    immutable = {Path(historical_path), Path(abyss_path), Path(abyss_path).with_name('validate_fixed_replay.py'),
                 Path(__file__), ROOT / 'tools/validate_sound_replay.py', ROOT / 'tools/validate_capture_replay.py'}
    immutable.update(path for pair in pairs for path in pair)
    immutable.update((ROOT / 'docs/validation').glob('*.json'))
    immutable.update(path for path in (ROOT / 'backend').rglob('*')
                     if path.is_file() and '__pycache__' not in path.parts and path.suffix in ('.py', '.json', '.wav'))
    hashes = {str(path.resolve()): presence.sha256(path) for path in sorted(immutable)}
    for capture, records in pairs:
        prior = frozen_by_capture[capture]
        if records != Path(prior['expected_records']).resolve():
            raise ValueError('Frozen journal path differs')
        if prior['presence']['input_sha256'] != {'capture': presence.sha256(capture), 'expected_records': presence.sha256(records)}:
            raise ValueError('Frozen replay inputs changed')
    assets = sound.inspect_sound_assets()
    vendor = presence.verify_vendor()
    if not assets['passed'] or vendor['contract'] != '1.5.1':
        raise ValueError('Expected unchanged sounds and reviewed vendor 1.5.1')
    cases = []
    presence_keys = ('actual', 'expected', 'packets_read', 'pipeline_stats', 'frozen_canonical_identity_checks', 'protocol_errors', 'reference_errors')
    for index, (capture, records) in enumerate(pairs):
        frozen = frozen_by_capture[capture]
        contacts = presence.replay(capture, records)
        audio = replay(capture, records)
        old_sound = frozen['sound_simulated']
        final_by_flow = {flow: value['final_contacts'] for flow, value in contacts['actual'].items()}
        checks = {
            'presence_matches_fixed_reference': all(contacts[key] == frozen['presence'][key] for key in presence_keys),
            'historical_six_presence_unchanged': index >= 6 or all(contacts[key] == historical['cases'][index][key] for key in presence_keys),
            'ordered_default_audio_matches_reference': audio['actual_requests_sha256'] == old_sound['actual_requests_sha256'],
            'default_audio_counts_match_reference': audio['actual_counts'] == old_sound['actual_counts'],
            'service_final_roster_matches_presence_replay': audio['final_contacts_by_flow'] == final_by_flow,
        }
        passed = contacts['passed'] and audio['passed'] and all(checks.values())
        cases.append({'capture': str(capture), 'expected_records': str(records), 'presence': contacts,
                      'default_sound': audio, 'checks': checks, 'passed': passed})
        print(json.dumps({'default_case': index + 1, 'passed': passed, 'alerts': audio['actual_counts'], 'checks': checks}), flush=True)
    representative = next((case for case in cases if case['default_sound']['actual_counts']['elyos'] and case['default_sound']['actual_counts']['asmodian']), None)
    if representative is None:
        raise ValueError('No representative capture contains both factions')
    combinations = []
    baseline = representative['default_sound']
    for settings in ({1: False, 2: True}, {1: True, 2: False}, {1: False, 2: False}):
        audio = replay(Path(representative['capture']), Path(representative['expected_records']), settings=settings)
        checks = {key + '_unchanged': audio[key] == baseline[key] for key in (
            'actual_wire', 'pipeline_stats', 'packets_read', 'service_domain_transitions',
            'service_domain_transitions_sha256', 'final_contacts', 'final_contacts_by_flow', 'transport_resets')}
        audio['presence_checks_against_default'] = checks
        audio['passed'] = audio['passed'] and all(checks.values())
        combinations.append(audio)
        print(json.dumps({'settings': audio['settings'], 'passed': audio['passed'], 'alerts': audio['actual_counts']}), flush=True)
    unchanged = all(presence.sha256(path) == value for path, value in hashes.items())
    stable_assets = assets == sound.inspect_sound_assets()
    stable_vendor = vendor == presence.verify_vendor()
    totals = {
        'default_captures': len(cases), 'extra_muted_replays': len(combinations),
        'records_default': sum(case['presence']['pipeline_stats']['records'] for case in cases),
        'packets_default': sum(case['presence']['packets_read'] for case in cases),
        'identity_checks_default': sum(case['presence']['frozen_canonical_identity_checks'] for case in cases),
        'default_alerts': sum(case['default_sound']['actual_counts']['total'] for case in cases),
    }
    report = {
        'schemaVersion': 1, 'checkedOn': '2026-12-09', 'vendor': vendor,
        'cases': cases, 'representative_capture': representative['capture'], 'muted_combinations': combinations,
        'totals': totals, 'sound_assets': assets, 'protected_input_and_code_sha256': hashes,
        'inputs_code_and_history_unchanged': unchanged, 'sound_assets_unchanged': stable_assets, 'vendor_unchanged': stable_vendor,
        'passed': unchanged and stable_assets and stable_vendor and all(case['passed'] for case in cases) and all(case['passed'] for case in combinations),
        'scope': 'Seven actual offline packet streams through production pipeline/service with injected audio; three additional faction settings on a both-factions capture.',
        'limits': ['No live capture, real sound, UI, installer, minimap or universal game compatibility test.',
                   'Transitions/identities/final roster are checked; muting does not alter presence or replay muted admissions.',
                   'Targeted cancellation during concurrent arrivals and UI acknowledgement timing are covered by separate service/Flutter tests.'],
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('x', encoding='utf-8', newline='\n') as target:
        json.dump(report, target, ensure_ascii=False, indent=2)
        target.write('\n')
    print(json.dumps({'passed': report['passed'], 'totals': totals, 'output': str(output)}), flush=True)
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--historical-reference', type=Path, default=ROOT / 'docs/validation/installer_six_capture_replay.json')
    parser.add_argument('--abyss-reference', type=Path, required=True)
    parser.add_argument('--output', type=Path, default=ROOT / 'docs/validation/sound_controls_replay.json')
    args = parser.parse_args()
    raise SystemExit(validate(args.historical_reference.resolve(), args.abyss_reference.resolve(), args.output))
