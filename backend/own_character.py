"""Bounded own-character observations; never a source of contact presence.

OWN-STATE-01 keeps only the last proven observation and the four LOC-01
contributors. The caller supplies the existing roster's own identity binding.
C2S, candidate CharDetail coordinates and sprint-response bindings are excluded.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import math

try:
    from .player_activity import decode_activity_record
    from .vendor.aion_effects import DecodeError, _Reader, SOURCE, decode_event
    from .vendor.aion_identity_extensions import decode_additional as identity
    from .vendor.aion_location_formats import decode_additional as location
except ImportError:
    from player_activity import decode_activity_record
    from vendor.aion_effects import DecodeError, _Reader, SOURCE, decode_event
    from vendor.aion_identity_extensions import decode_additional as identity
    from vendor.aion_location_formats import decode_additional as location


REVIEWED = frozenset(('33 36', '21 36', '01 40', '02 40',
                      '1A 37', '1E 37', '2A 38', '2B 38'))
IDENTITY_FIELDS = ('entity_id_raw', 'character_name', 'faction_code_raw',
                   'class_code_raw', 'level_raw')
STOP_SOURCE = (
    'Questlog 0.1.61, .output/electron/workers/aion-2/combat.cjs, '
    'function ks bytes [200329,200588), sha256='
    'ae0f8cdb5b1dd1170021e9c84ce3157fcd38e0fd0422735105cc27b1341622e2'
)


def _position(opcode, body):
    if opcode in ('2A 38', '2B 38'):
        parsed = decode_event(opcode, body)
        if parsed['decode_status'] != 'decoded':
            return None
        fields = parsed['fields']
        return (fields['caster_entity_id_raw'], fields['caster_position'],
                parsed, ('caster_entity_id_raw', 'caster_position.x',
                         'caster_position.y', 'caster_position.z'), 'buff_caster')
    # Stop uses the existing reviewed u8-mask/state reader, not the emulator's
    # incompatible u16-mask writer. Unknown/trailing variants remain unconsumed.
    if opcode == '1A 37' and decode_activity_record(opcode, body) is None:
        return None
    reader = _Reader(body)
    entity = reader.varint('entity_id_raw')
    flags = reader.u8('flags_raw')
    if opcode == '1A 37':
        reader.u8('state_raw')
        if flags & 1:
            reader.u8('optional_before_position_raw')
    else:
        # Only the gravity-start mask validated in the local corpus is admitted.
        # It carries a leading optional byte and one trailing optional byte.
        if flags != 0x11:
            return None
        reader.u8('optional_before_position_raw')
    coordinates = reader.position('position')
    reader.u16('heading_raw')
    if opcode == '1A 37':
        if flags & 4:
            reader.u8('penalty_on')
        if flags & 8:
            reader.i64('penalty_ms')
    else:
        reader.position('velocity')
        reader.u8('optional_tail_raw')
    if reader.pos != len(body) or not 0 < entity <= 0xffffffff:
        return None
    parsed = {'field_offsets': reader.offsets,
              'source': STOP_SOURCE if opcode == '1A 37' else SOURCE,
              'decode_status': 'decoded'}
    return (entity, coordinates, parsed,
            ('entity_id_raw', 'position.x', 'position.y', 'position.z'),
            'move_stop' if opcode == '1A 37' else 'gravity_start')


class OwnCharacterObservations:
    """Optional companion of Roster, bounded independently from its contacts.

    Capacity or unsupported observation cannot reject a contact or change its
    epoch. No history, timer, interpolation, files or JSONL messages are used.
    """

    def __init__(self, max_flows=64):
        if type(max_flows) is not int or max_flows < 1:
            raise ValueError('positive own-state flow bound required')
        self.max_flows = max_flows
        self._states = {}
        self._next_epoch = 0
        self._sequence = 0

    def _new(self, flow):
        if flow not in self._states and len(self._states) >= self.max_flows:
            return None
        self._next_epoch += 1
        state = {
            'flowId': flow, 'ownEpoch': self._next_epoch,
            'identity': None, 'targetLocation': None, 'currentLocation': None,
            'lastPosition': None, 'positionObservationCount': 0,
            'locationStatus': 'unknown', 'invalidationReason': None,
            '_environmentState': None, '_environmentSetting': None,
        }
        self._states[flow] = state
        return state

    def reset(self, flow):
        self._states.pop(flow, None)

    def clear(self):
        self._states.clear()

    def snapshot(self):
        return [deepcopy({key: value for key, value in state.items()
                          if not key.startswith('_')})
                for _, state in sorted(self._states.items())]

    def _invalidate_location(self, state, reason):
        state['currentLocation'] = None
        state['locationStatus'] = 'confirmation_rejected'
        state['invalidationReason'] = reason

    def observe(self, flow, opcode, body, received_at, *, event=None, bound_self=None):
        """Admit an observation, without changing the caller's presence decisions.

        received_at is capture receipt UNIX seconds, not the simulation clock.
        sequence orders these callbacks even inside one equal-timestamp bundle.
        Expected malformed/unsupported fields are ignored conservatively.
        """
        if opcode not in REVIEWED:
            return False
        if (not isinstance(flow, str) or not flow or len(flow) > 512
                or not isinstance(body, (bytes, bytearray, memoryview))
                or len(body) > 65536
                or type(received_at) not in (int, float)
                or not math.isfinite(received_at) or received_at < 0):
            return False
        self._sequence += 1
        raw = bytes(body)

        def proof(parsed, fields):
            documentation = parsed.get('identity_extension_documentation', {})
            return {
                'opcode': opcode, 'direction': 'S2C', 'receivedAt': received_at,
                'sequence': self._sequence, 'bodyBytes': len(raw),
                'bodySha256': hashlib.sha256(raw).hexdigest(),
                'decodeStatus': parsed['decode_status'],
                'formatSource': documentation.get('source', parsed['source']),
                'fieldOffsets': {key: deepcopy(parsed['field_offsets'][key])
                                 for key in fields},
            }

        try:
            if opcode == '21 36':
                # This observer follows the same primary reset but has its own
                # epoch counter; it must never allocate a contact-flow epoch.
                self.reset(flow)
                parsed = location(opcode, raw)
                if (event != {'type': 'reset', 'reason': 'map_preparation'}
                        or parsed['decode_status'] != 'decoded'
                        or parsed['fields']['target_map_id'] <= 0):
                    return False
                state = self._new(flow)
                if state is None:
                    return False
                fields = parsed['fields']
                state['targetLocation'] = {
                    'mapId': fields['target_map_id'],
                    'position': fields['target_position'],
                    'source': proof(parsed, ('target_map_id', 'target_position.x',
                                             'target_position.y', 'target_position.z')),
                }
                state['locationStatus'] = 'prepared'
                return True

            if opcode == '33 36':
                if (not isinstance(event, dict) or event.get('type') != 'self'
                        or type(bound_self) is not int or bound_self <= 0
                        or event.get('entityId') != bound_self):
                    return False
                parsed = identity(opcode, raw)
                if parsed.get('identity_extension_status') != 'interpreted_prefix':
                    return False
                fields = parsed['fields']
                if any(event.get(key) != fields[field] for key, field in (
                    ('entityId', 'entity_id_raw'), ('name', 'character_name'),
                    ('factionCode', 'faction_code_raw'), ('classCode', 'class_code_raw'),
                )):
                    return False
                state = self._states.get(flow)
                if state is not None and state['identity'] is not None:
                    # A second identity cannot inherit an old coordinate or
                    # previous map confirmation, even when its entity ID repeats.
                    state['lastPosition'] = None
                    state['positionObservationCount'] = 0
                    if state['currentLocation'] is not None:
                        self._invalidate_location(state, 'new_own_identity_requires_new_prepare')
                if state is None:
                    state = self._new(flow)
                if state is None:
                    return False
                if (state['_environmentState'] is not None
                        or state['_environmentSetting'] is not None):
                    self._invalidate_location(state, 'own_identity_arrived_after_environment')
                state['identity'] = {
                    'entityId': bound_self, 'name': fields['character_name'],
                    'nominalFactionCode': fields['faction_code_raw'],
                    'effectiveFactionCode': None,
                    'classCode': fields['class_code_raw'], 'classKey': event['classKey'],
                    'level': fields['level_raw'], 'source': proof(parsed, IDENTITY_FIELDS),
                }
                return True

            state = self._states.get(flow)
            if state is None:
                return False
            if opcode in ('01 40', '02 40'):
                parsed = location(opcode, raw)
                if parsed['decode_status'] != 'decoded':
                    self._invalidate_location(state, 'unsupported_environment_record')
                    return False
                fields = parsed['fields']
                observation = {'mapId': fields['map_id_raw'],
                               'entering': fields['entering_raw'],
                               'source': proof(parsed, ('map_id_raw', 'entering_raw'))}
                return self._environment(state, opcode, observation, bound_self)

            own = state['identity']
            if (own is None or own['entityId'] != bound_self
                    or type(bound_self) is not int):
                return False
            decoded = _position(opcode, raw)
            if decoded is None:
                return False
            entity, coordinates, parsed, spans, kind = decoded
            if entity != bound_self:
                return False
            current = state['currentLocation']
            state['lastPosition'] = {
                'entityId': entity, 'coordinates': coordinates,
                'observationKind': kind,
                'mapId': current['mapId'] if current is not None else None,
                'source': proof(parsed, spans),
            }
            state['positionObservationCount'] += 1
            return True
        except DecodeError:
            # Optional enrichment may fail closed; it cannot reset healthy
            # detection or spend the capture service's format-failure budget.
            if opcode in ('21 36', '33 36'):
                self.reset(flow)
            elif opcode in ('01 40', '02 40') and flow in self._states:
                self._invalidate_location(self._states[flow], 'malformed_environment_record')
            return False

    def _environment(self, state, opcode, observation, bound_self):
        key = '_environmentState' if opcode == '01 40' else '_environmentSetting'
        state[key] = observation
        current = state['currentLocation']
        if current is not None and observation['mapId'] != current['mapId']:
            self._invalidate_location(state, 'environment_current_map_mismatch')
            return False
        if observation['entering'] != 1 or state['invalidationReason'] is not None:
            return False
        if current is not None:
            return False
        target, own = state['targetLocation'], state['identity']
        if target is None:
            return False
        if observation['mapId'] != target['mapId']:
            self._invalidate_location(state, 'environment_target_map_mismatch')
            return False
        if (own is None or own['entityId'] != bound_self
                or not target['source']['sequence'] < own['source']['sequence']
                < observation['source']['sequence']):
            self._invalidate_location(state, 'missing_fresh_own_identity_or_coherent_binding')
            return False
        if opcode == '01 40':
            if state['_environmentSetting'] is not None:
                self._invalidate_location(state, 'environment_messages_out_of_order')
                return False
            state['locationStatus'] = 'awaiting_environment_setting'
            return True
        environment = state['_environmentState']
        if (environment is None or environment['entering'] != 1
                or environment['mapId'] != target['mapId']
                or not own['source']['sequence'] < environment['source']['sequence']
                < observation['source']['sequence']):
            self._invalidate_location(state, 'missing_matching_prior_environment_enter')
            return False
        state['currentLocation'] = {
            'mapId': target['mapId'], 'ownEntityId': own['entityId'],
            'confirmationKind': 'server_environment_entered', 'ruleId': 'LOC-01',
            'receivedAt': observation['source']['receivedAt'],
            'evidence': {'target': deepcopy(target['source']),
                         'identity': deepcopy(own['source']),
                         'environmentState': deepcopy(environment['source']),
                         'environmentSetting': deepcopy(observation['source'])},
        }
        state['locationStatus'] = 'confirmed_server_context'
        return True
