"""Distances between confirmed observations, independent of the production UI."""
from __future__ import annotations

from copy import deepcopy
import math

try:
    from .bindings import load
except ImportError:
    from bindings import load


class DistanceModel:
    def __init__(self, dependencies=None):
        self.deps = dependencies or load()
        self.roster = self.deps.Roster()
        self.tracker = self.deps.Tracker()
        self._own = {}
        self._rows = {}
        self._disabled = set()
        self._ordinal = 0
        self.warning = None
        self.stats = dict(records=0, ownUpdates=0, contactUpdates=0, geometryComputations=0)

    def clear(self):
        self.roster.clear()
        self.tracker = self.deps.Tracker()
        self._own.clear()
        self._rows.clear()
        self._disabled.clear()
        self.warning = None

    def reset(self, flow, reason='reset'):
        self.roster.reset(flow, reason)
        self.tracker.reset(flow)
        self._own.pop(flow, None)
        self._rows.pop(flow, None)
        self._disabled.discard(flow)
        if not self._disabled:
            self.warning = None

    @staticmethod
    def _time(value):
        if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
            raise ValueError('finite nonnegative observation time required')
        return value

    @staticmethod
    def _context(state):
        identity = (state or {}).get('identity') or {}
        source = identity.get('source') or {}
        location = (state or {}).get('currentLocation') or {}
        return ((state or {}).get('ownEpoch'), identity.get('entityId'),
                source.get('sequence'), source.get('bodySha256'),
                location.get('mapId'), (state or {}).get('invalidationReason'))

    def _cache(self, flow, at, entity=None):
        rows = self._rows.setdefault(flow, {})
        if entity is None:
            rows.clear()
        else:
            for key in [key for key, row in rows.items() if row['entityId'] == entity]:
                del rows[key]
        for pair in self.tracker.pairs(flow, at, entity_id=entity):
            rows[pair['contactKey']] = pair
            if pair['distanceGameUnits'] is not None:
                self.stats['geometryComputations'] += 1

    def record(self, flow, opcode, body, timestamp):
        at = self._time(timestamp)
        self._ordinal += 1
        self.stats['records'] += 1
        # The same authoritative decoder/Roster order as the validated replay.
        event = self.deps.decode(opcode, body)
        membership = event is not None and event['type'] in ('upsert', 'remove', 'self', 'reset')
        if event is not None:
            self.roster.apply(flow, event)
            if event['type'] == 'reset':
                self.tracker.reset(flow)
                self._rows.pop(flow, None)
                self._own.pop(flow, None)
                self._disabled.discard(flow)
        own_changed = self.roster.observe_own_record(flow, opcode, body, at, event)
        if flow in self._disabled:
            return
        try:
            if membership:
                contacts = [row for row in self.roster.snapshot() if row['key'].startswith(flow+'/')]
                self.tracker.sync_contacts(flow, contacts, at)
            context_changed = point_changed = False
            if own_changed or opcode in self.deps.OWN_REVIEWED or (event and event['type'] == 'self'):
                own = next((state for state in self.roster.own_snapshot() if state['flowId'] == flow), None)
                context_changed = self._context(own) != self._context(self._own.get(flow))
                previous = self.tracker.own_position(flow)
                self.tracker.sync_own(flow, own, at)
                current = self.tracker.own_position(flow)
                point_changed = previous != current
                if current is not None and point_changed:
                    self.stats['ownUpdates'] += 1
                if own is None:
                    self._own.pop(flow, None)
                else:
                    self._own[flow] = own
            observation = self.deps.extract(opcode, body, {'direction':'S2C', 'receivedAt':at})
            contact_changed = observation is not None and self.tracker.record_contact(
                flow, observation, at, self._ordinal, frame=None)
            if contact_changed:
                self.stats['contactUpdates'] += 1
            if context_changed or point_changed or (event and event['type'] in ('self', 'reset')):
                self._cache(flow, at)
            else:
                entities = set()
                if membership:
                    entities.add(event['entityId'])
                if contact_changed:
                    entities.add(observation['entityId'])
                for entity in entities:
                    self._cache(flow, at, entity)
        except Exception as error:
            # Projection failure cannot alter membership or become a protocol
            # error. Disable only this flow until its reset/restart.
            self._disabled.add(flow)
            self.tracker.reset(flow)
            self._rows.pop(flow, None)
            self.warning = 'Lecture des positions interrompue : '+type(error).__name__

    def view(self, now):
        now = self._time(now)
        own_rows = []
        for flow, state in self._own.items():
            point = self.tracker.own_position(flow) if flow not in self._disabled else None
            identity = state.get('identity') or {}
            age = now-point['receivedAt'] if point else None
            own_rows.append({'flowId':flow, 'name':identity.get('name') or str(identity.get('entityId', '?')),
                             'coordinates':point['coordinates'] if point and age >= 0 else None,
                             'ageSeconds':age, 'source':point['source'].get('opcode') if point else None,
                             'mapId':point.get('mapId') if point else None})
        rows = []
        for flow, cached in self._rows.items():
            for pair in cached.values():
                own, other = pair['ownPosition'], pair['contactPosition']
                own_age = now-own['receivedAt'] if own else None
                other_age = now-other['receivedAt'] if other else None
                distance = pair['distanceGameUnits']
                state = 'missing'
                if any(age is not None and age < 0 for age in (own_age, other_age)):
                    state, distance = 'invalid', None
                elif pair['status'] == 'observation_geometry' and distance is not None:
                    state = 'recent' if max(own_age, other_age) < 2 else 'old'
                elif pair['status'] not in ('missing_own_position', 'missing_contact_position'):
                    state, distance = 'invalid', None
                rows.append({'key':pair['contactKey'],'name':pair['name'],'factionCode':pair['factionCode'],
                             'distanceGameUnits':distance,'approximateMeters':distance/100 if distance is not None else None,
                             'ownAgeSeconds':own_age,'contactAgeSeconds':other_age,'state':state,
                             'mapStatus':pair['mapStatus'],'ownSource':own['source'].get('opcode') if own else None,
                             'contactSource':other['source'].get('opcode') if other else None,
                             'lastAppearanceSequence':pair['lastAppearanceSequence'],
                             'distanceMetersVerified':None,'currentDistanceMeters':None,
                             'metreConversionValidated':False})
        if self._disabled:
            for contact in self.roster.snapshot():
                if any(contact['key'].startswith(flow+'/') for flow in self._disabled):
                    rows.append({'key':contact['key'],'name':contact['name'],'factionCode':contact['factionCode'],
                                 'distanceGameUnits':None,'approximateMeters':None,'ownAgeSeconds':None,
                                 'contactAgeSeconds':None,'state':'invalid','mapStatus':'unknown',
                                 'ownSource':None,'contactSource':None,
                                 'lastAppearanceSequence':contact['lastAppearanceSequence'],
                                 'distanceMetersVerified':None,'currentDistanceMeters':None,
                                 'metreConversionValidated':False})
        rows.sort(key=lambda row:row['lastAppearanceSequence'], reverse=True)
        return {'own':own_rows,'contacts':rows,'stats':dict(self.stats),'warning':self.warning}
