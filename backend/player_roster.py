"""Single authority for observed contacts, scoped to flow and world epoch.

Silence and time do not remove players. No historical cache is restored.
"""
from __future__ import annotations

from copy import deepcopy

try:
    from .player_appearance import copy_appearance
    from .player_health import MAX_HEALTH_VALUE
    from .own_character import OwnCharacterObservations
except ImportError:
    from player_appearance import copy_appearance
    from player_health import MAX_HEALTH_VALUE
    from own_character import OwnCharacterObservations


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
        self._own_observations = OwnCharacterObservations(max_flows=max_flows)

    def _flow(self, flow_id):
        if not isinstance(flow_id, str) or not flow_id or len(flow_id) > 512:
            raise ValueError('invalid flow identifier')
        if flow_id not in self._flows:
            if len(self._flows) >= self.max_flows:
                raise RosterLimitError('roster flow limit reached')
            self._next_epoch += 1
            self._flows[flow_id] = {
                'epoch': self._next_epoch, 'self': None, 'players': {},
                'abyss': {}, 'teams': {}, 'ownSide': None,
            }
        return self._flows[flow_id]

    def apply(self, flow_id: str, event: dict) -> bool:
        if not isinstance(event, dict):
            raise ValueError('event must be a mapping')
        kind = event.get('type')
        if kind == 'reset':
            return self.reset(flow_id, event.get('reason', 'reset'))
        if kind not in ('self', 'upsert', 'remove', 'activity', 'health'):
            raise ValueError('unknown roster event')
        entity = event.get('entityId')
        if type(entity) is not int or not 0 < entity <= 0xffffffff:
            raise ValueError('invalid entity identifier')
        if kind == 'health':
            changes = event.get('changes')
            if (not isinstance(changes, dict) or not changes
                    or not set(changes) <= {'hp', 'hpMax'}
                    or any(value is not None and (type(value) is not int
                               or not 0 <= value <= MAX_HEALTH_VALUE)
                           for value in changes.values())):
                raise ValueError('invalid health fields')
            flow = self._flows.get(flow_id)
            contact = flow['players'].get(entity) if flow else None
            if contact is None:
                return False
            # Seed once from this presence, then track explicit point updates.
            # An unknown received later must never revive the appearance value.
            prior = contact.get('health')
            appearance = contact.get('appearance', {})
            health = dict(prior) if prior else {
                'hp': appearance.get('hp'), 'hpMax': appearance.get('hpMax'),
                'hpPercent': None,
            }
            health.update({key: str(value) if value is not None else None
                           for key, value in changes.items()})
            hp, maximum = health['hp'], health['hpMax']
            health['hpPercent'] = (
                100.0 * int(hp) / int(maximum)
                if hp is not None and maximum is not None and 0 <= int(hp) <= int(maximum)
                and int(maximum) > 0 else None
            )
            if health == prior:
                return False
            contact['health'] = health
            return True
        if kind == 'activity':
            changes = event.get('changes')
            if (not isinstance(changes, dict) or not changes
                    or not set(changes) <= {'inCombat', 'isFlying'}
                    or any(value is not None and type(value) is not bool
                           for value in changes.values())):
                raise ValueError('invalid activity fields')
            flow = self._flows.get(flow_id)
            contact = flow['players'].get(entity) if flow else None
            if contact is None:
                return False
            activity = contact['activity']
            changed = any(activity[key] is not value for key, value in changes.items())
            if changed:
                activity.update(changes)
            return changed
        if kind == 'remove':
            flow = self._flows.get(flow_id)
            if flow:
                flow['abyss'].pop(entity, None)
            return bool(flow and flow['players'].pop(entity, None) is not None)
        if kind == 'self':
            flow = self._flow(flow_id)
            changed = False
            if flow['self'] is not None and flow['self'] != entity:
                changed = self.reset(flow_id, 'self_identity_changed')
                flow = self._flow(flow_id)
            flow['self'] = entity
            flow['abyss'].pop(entity, None)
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
        appearance = copy_appearance(event['appearance']) if 'appearance' in event else None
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
            'activity': {
                'inCombat': appearance['inCombat'] if appearance is not None else None,
                'isFlying': True if appearance is not None and appearance['movementCode'] in (7, 8) else None,
            },
        }
        if appearance is not None:
            contact['appearance'] = appearance
        flow['abyss'].pop(entity, None)
        flow['players'][entity] = contact
        return True

    def orient_abyss(self, flow_id, event, home_server):
        """Project validated 45/17 sides after apply, before snapshot, PvP and audio.

        Keep raw sides per presence. Only a change of orientation revisits
        existing cards. A conflicting match stays unknown until a flow reset.
        """
        flow = self._flows[flow_id]
        entity = event['entityId']
        sides, teams = flow['abyss'], flow['teams']
        if event['type'] == 'self':
            flow['home'] = home_server
        else:
            if entity not in flow['players']:
                return []
            side = event['abyssSideRaw'] & 7
            sides[entity] = side
            server = event['abyssServerId']
            if teams is not None and server and side in (1, 2):
                # Observed pair model: one server per side, in either order.
                if (teams.setdefault(server, side) != side
                        or len(set(teams.values())) != len(teams)):
                    flow['teams'] = teams = None

        # A match may predate the first confirmed login on a separate flow.
        # Only the profile's number can be reused, never its character or side.
        if 'home' not in flow and home_server is not None:
            flow['home'] = home_server
        origin = flow.get('home')
        own = None
        if teams and origin:
            if origin in teams:
                own = teams[origin]
            elif len(teams) == 1:
                own = 3 - next(iter(teams.values()))

        changed = []
        if own != flow['ownSide']:
            flow['ownSide'] = own
            for key, raw in sides.items():
                contact = flow['players'][key]
                code = self._relative_code(own, raw)
                if contact['factionCode'] != code:
                    contact['factionCode'] = code
                    if key != entity:
                        changed.append(contact)
        if event['type'] == 'upsert':
            code = self._relative_code(own, sides[entity])
            flow['players'][entity]['factionCode'] = event['factionCode'] = code
        return changed

    @staticmethod
    def _relative_code(own, side):
        if own is None or side not in (1, 2):
            return 0
        return 1 if side != own else 2

    def ely_key(self, flow_id, own_id, entity_id):
        """Resolve an active Ely only in the bound character's current context."""
        flow = self._flows.get(flow_id)
        if flow is None or flow['self'] != own_id:
            return None
        contact = flow['players'].get(entity_id)
        return contact['key'] if contact and contact['factionCode'] == 1 else None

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
        self._own_observations.reset(flow_id)
        flow = self._flows.pop(flow_id, None)
        return bool(flow and flow['players'])

    def clear(self) -> bool:
        changed = any(flow['players'] for flow in self._flows.values())
        self._flows.clear()
        self._own_observations.clear()
        return changed

    def observe_own_record(self, flow_id, opcode, body, timestamp, event=None):
        """Optional enrichment after apply(); never alters contact authority."""
        flow = self._flows.get(flow_id)
        return self._own_observations.observe(
            flow_id, opcode, body, timestamp, event=event,
            bound_self=flow['self'] if flow is not None else None,
        )

    def own_snapshot(self) -> list[dict]:
        """Last own observations, copied; not part of player JSONL snapshots."""
        return self._own_observations.snapshot()

    def snapshot(self) -> list[dict]:
        return [
            deepcopy(contact)
            for _, flow in sorted(self._flows.items())
            for _, contact in sorted(flow['players'].items())
        ]


# Service name and concise test/replay name refer to the same authority.
PlayerRoster = Roster
