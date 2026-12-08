"""Single authority for observed contacts, scoped to flow and world epoch.

Silence and time do not remove players. No historical cache is restored.
"""
from __future__ import annotations


class RosterLimitError(ValueError):
    """Caller must diagnose and invalidate the affected capture/flow."""


class Roster:
    def __init__(self, max_contacts: int = 2048, max_flows: int = 64):
        if (
            type(max_contacts) is not int or max_contacts < 1
            or type(max_flows) is not int or max_flows < 1
        ):
            raise ValueError('positive roster bounds required')
        self.max_contacts = max_contacts
        self.max_flows = max_flows
        self._flows = {}
        self._next_epoch = 0
        self._last_appearance_sequence = 0

    def _flow(self, flow_id):
        if not isinstance(flow_id, str) or not flow_id or len(flow_id) > 512:
            raise ValueError('invalid flow identifier')
        if flow_id not in self._flows:
            if len(self._flows) >= self.max_flows:
                raise RosterLimitError('roster flow limit reached')
            self._next_epoch += 1
            self._flows[flow_id] = {
                'epoch': self._next_epoch, 'self': None, 'players': {},
            }
        return self._flows[flow_id]

    def apply(self, flow_id: str, event: dict) -> bool:
        if not isinstance(event, dict):
            raise ValueError('event must be a mapping')
        kind = event.get('type')
        if kind == 'reset':
            return self.reset(flow_id, event.get('reason', 'reset'))
        if kind not in ('self', 'upsert', 'remove'):
            raise ValueError('unknown roster event')
        entity = event.get('entityId')
        if type(entity) is not int or not 0 < entity <= 0xffffffff:
            raise ValueError('invalid entity identifier')
        if kind == 'remove':
            flow = self._flows.get(flow_id)
            return bool(flow and flow['players'].pop(entity, None) is not None)
        if kind == 'self':
            flow = self._flow(flow_id)
            changed = False
            if flow['self'] is not None and flow['self'] != entity:
                changed = self.reset(flow_id, 'self_identity_changed')
                flow = self._flow(flow_id)
            flow['self'] = entity
            return flow['players'].pop(entity, None) is not None or changed
        name = event.get('name')
        faction = event.get('factionCode')
        code = event.get('classCode')
        key = event.get('classKey')
        if (
            not isinstance(name, str) or not name or len(name.encode('utf8')) > 255
            or type(faction) is not int or not 0 <= faction <= 255
            or type(code) is not int or not 0 <= code <= 0xffffffff
            or key not in (
                'gladiator', 'templar', 'ranger', 'assassin', 'elementalist',
                'sorcerer', 'cleric', 'chanter', 'fighter', 'unknown',
            )
        ):
            raise ValueError('invalid contact fields')
        prior = self._flows.get(flow_id)
        if prior and prior['self'] == entity:
            return False
        is_new = prior is None or entity not in prior['players']
        count = sum(len(flow['players']) for flow in self._flows.values())
        if is_new and count >= self.max_contacts:
            raise RosterLimitError('roster contact limit reached')
        flow = self._flow(flow_id)
        # Local processing order survives skipped snapshots and flow resets.
        self._last_appearance_sequence += 1
        contact = {
            'key': f'{flow_id}/{flow["epoch"]}/{entity}', 'entityId': entity,
            'name': name, 'factionCode': faction, 'classCode': code, 'classKey': key,
            'lastAppearanceSequence': self._last_appearance_sequence,
        }
        flow['players'][entity] = contact
        return True

    def contains(self, flow_id: str, entity_id: int) -> bool:
        """Query current presence without creating a flow or exposing its state."""
        if (
            not isinstance(flow_id, str) or not flow_id or len(flow_id) > 512
            or type(entity_id) is not int or not 0 < entity_id <= 0xffffffff
        ):
            raise ValueError('invalid contact identifier')
        flow = self._flows.get(flow_id)
        return flow is not None and entity_id in flow['players']

    def reset(self, flow_id: str, reason: str = 'reset') -> bool:
        flow = self._flows.pop(flow_id, None)
        return bool(flow and flow['players'])

    def clear(self) -> bool:
        changed = any(flow['players'] for flow in self._flows.values())
        self._flows.clear()
        return changed

    def snapshot(self) -> list[dict]:
        return [
            dict(contact)
            for _, flow in sorted(self._flows.items())
            for _, contact in sorted(flow['players'].items())
        ]


# Service name and concise test/replay name refer to the same authority.
PlayerRoster = Roster
