"""Session-only PvP encounters. Never mutate the live roster or a published card."""
from __future__ import annotations

from collections import deque
from copy import deepcopy
from dataclasses import dataclass
from uuid import uuid4


@dataclass
class _Encounter:
    flow: str
    expires: float
    entry: dict
    linked: bool = True

    @property
    def opponent(self):
        return self.entry['opponent']

    def close(self, outcome):
        # The output thread may still hold the previous entry.
        self.entry = dict(self.entry, outcome=outcome)


class PvpHistory:
    def __init__(self, roster, emit, decoder):
        self._roster = roster
        self._emit = emit
        self._decode = decoder
        self._own = {}
        self._rows = deque(maxlen=50)
        self._deadline = float('inf')
        self.players = ()  # Last published, enriched roster, also used by live cards.

    def _active(self, flow=None):
        for row in self._rows:
            if row.entry['outcome'] == 'ongoing' and (flow is None or row.flow == flow):
                yield row

    def _publish(self):
        self._deadline = min((row.expires for row in self._active()), default=float('inf'))
        self._emit({'type': 'pvp_history', 'entries': [row.entry for row in self._rows]})

    def tick(self, now):
        if now < self._deadline:
            return
        expired = [row for row in self._active() if now >= row.expires]
        if expired:
            for row in expired:
                row.close('unfinished')
            self._publish()
        else:  # Renewed by a direct effect since the last publication.
            self._deadline = min((row.expires for row in self._active()), default=float('inf'))

    def reset(self, flow=None):
        if flow is None:
            self._own.clear()
            self.players = ()
        else:
            self._own.pop(flow, None)
        rows = list(self._active(flow))
        if rows:
            for row in rows:
                row.close('unfinished')
            self._publish()

    def event(self, flow, event, now):
        kind = event['type']
        if kind == 'reset':
            self.reset(flow)
            return
        owner = self._own.get(flow)
        entity = event['entityId']
        if kind == 'self':
            if owner and any(owner[k] != event[k] for k in ('entityId', 'name', 'classKey', 'factionCode')):
                self.reset(flow)
            identity = next((s['identity'] for s in self._roster.own_snapshot()
                             if s['flowId'] == flow), None)
            level = identity.get('level') if identity and identity['entityId'] == entity else None
            self._own[flow] = dict(event, level=level)
            return
        if not owner or self._deadline == float('inf'):
            return
        self.tick(now)
        changed = False
        for row in self._active(flow):
            same_entity = entity == row.opponent['entityId']
            if kind == 'remove' and same_entity:
                row.linked = False
            elif kind == 'upsert' and same_entity:
                if any(event[k] != row.opponent[k] for k in ('name', 'classKey', 'factionCode')):
                    row.close('unfinished')
                    changed = True
            elif kind == 'health' and event['changes'].get('hp') == 0:
                # The roster has validated a current integer HP, including for self.
                if entity == owner['entityId']:
                    row.close('ownZero' if row.linked else 'unfinished')
                    changed = True
                elif same_entity and row.linked:
                    row.close('opponentZero')
                    changed = True
        if changed:
            self._publish()

    def effects(self, flow, opcode, body, timestamp, now):
        owner = self._own.get(flow)
        if not owner or not self.players:
            return
        self.tick(now)
        decoded = self._decode(opcode, body)
        if not decoded or decoded.get('decode_status') != 'decoded' or (
                decoded.get('event_type') != 'direct_effect_records'):
            return
        own_id = owner['entityId']
        added = False
        for effect in decoded['fields']['records']:
            actor = effect.get('actor_entity_id_raw')
            target = effect.get('target_entity_id_raw')
            if type(actor) is not int or type(target) is not int or actor == target:
                continue
            if own_id not in (actor, target):
                continue
            other = target if actor == own_id else actor
            key = self._roster.ely_key(flow, own_id, other)
            if key is None:
                continue
            current = next((r for r in self._active(flow) if r.opponent['key'] == key), None)
            if current:
                current.expires = now + 180
                current.linked = True
                continue
            card = next((p for p in self.players if p['key'] == key), None)
            if card is None:
                continue
            entry = {
                'id': uuid4().hex, 'startedAt': timestamp, 'incoming': target == own_id,
                'ownName': owner['name'], 'ownClass': owner['classKey'], 'ownLevel': owner['level'],
                'opponent': deepcopy(card), 'outcome': 'ongoing',
            }
            self._rows.appendleft(_Encounter(flow, now + 180, entry))
            added = True
        if added:
            self._publish()
