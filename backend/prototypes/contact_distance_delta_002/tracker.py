"""Offline observation state only: never controls contact presence or live output."""
from copy import deepcopy
import math


def _time(value):
    if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
        raise ValueError('finite nonnegative observation time required')
    return value


def _xyz(value):
    if not isinstance(value, dict) or any(
        type(value.get(a)) not in (int, float) or not math.isfinite(value[a])
        for a in 'xyz'
    ):
        raise ValueError('three finite absolute coordinates required')
    return {a: value[a] for a in 'xyz'}


class PositionTracker:
    """Stores positions only for contacts admitted externally by the unchanged Roster.

    Presence revision and repeated own identity clear prior observations. No TTL
    removes contacts; all pair results remain geometry between received samples.
    """

    def __init__(self):
        self._flows = {}

    def _flow(self, flow_id):
        if not isinstance(flow_id, str) or not flow_id:
            raise ValueError('flow id required')
        return self._flows.setdefault(flow_id, {
            'contacts': {}, 'positions': {}, 'own': None, 'identityToken': None,
            'ownEpoch': None, 'ownId': None, 'mapId': None, 'locationInvalid': False,
        })

    def reset(self, flow_id):
        return self._flows.pop(flow_id, None) is not None

    def sync_contacts(self, flow_id, contacts, received_at):
        _time(received_at)
        flow = self._flow(flow_id)
        admitted = {}
        for contact in contacts:
            entity = contact['entityId']
            if type(entity) is not int or entity <= 0 or entity in admitted:
                raise ValueError('unique positive contact ids required')
            key = contact['key']
            if not isinstance(key, str) or not key.startswith(flow_id + '/'):
                raise ValueError('contact belongs to another flow')
            admitted[entity] = {
                'key': key, 'entityId': entity, 'name': contact['name'],
                'factionCode': contact['factionCode'],
                'appearanceSequence': contact['lastAppearanceSequence'],
                'admittedAt': received_at,
            }
            previous = flow['contacts'].get(entity)
            if previous and all(previous[k] == admitted[entity][k]
                                for k in ('key', 'appearanceSequence')):
                admitted[entity]['admittedAt'] = previous['admittedAt']
        changed = admitted != flow['contacts']
        for entity in list(flow['positions']):
            prior, current = flow['contacts'].get(entity), admitted.get(entity)
            if current is None or prior is None or any(
                current[k] != prior[k] for k in ('key', 'appearanceSequence')
            ):
                del flow['positions'][entity]
        flow['contacts'] = admitted
        return changed

    def sync_own(self, flow_id, own_state, received_at):
        now = _time(received_at)
        flow = self._flow(flow_id)
        if own_state is None:
            changed = flow['own'] is not None or flow['ownId'] is not None
            if flow['identityToken'] is not None:
                flow['positions'].clear()
            flow.update(own=None, ownId=None, mapId=None, identityToken=None,
                        ownEpoch=None, locationInvalid=False)
            return changed
        if own_state['flowId'] != flow_id:
            raise ValueError('own state belongs to another flow')
        identity = own_state.get('identity')
        identity_source = (identity or {}).get('source', {})
        token = (own_state.get('ownEpoch'), (identity or {}).get('entityId'),
                 identity_source.get('sequence'), identity_source.get('bodySha256'))
        if flow['identityToken'] is not None and flow['identityToken'] != token:
            flow['positions'].clear()
            flow['own'] = None
        flow['identityToken'] = token
        flow['ownEpoch'] = own_state.get('ownEpoch')
        flow['ownId'] = (identity or {}).get('entityId')
        location = own_state.get('currentLocation')
        flow['mapId'] = location['mapId'] if location else None
        flow['locationInvalid'] = bool(own_state.get('invalidationReason'))
        point = own_state.get('lastPosition')
        if (point is None or flow['locationInvalid'] or identity is None
                or point.get('entityId') != flow['ownId']):
            changed = flow['own'] is not None
            flow['own'] = None
            return changed
        point_time = _time(point['source']['receivedAt'])
        identity_time = identity_source.get('receivedAt')
        if identity_time is not None and point_time < _time(identity_time):
            raise ValueError('own position predates current identity')
        if point_time > now:
            raise ValueError('own position from the future')
        coordinates = _xyz(point['coordinates'])
        candidate = {
            'entityId': point['entityId'], 'coordinates': coordinates,
            'mapId': point.get('mapId'), 'receivedAt': point_time,
            'observationKind': point['observationKind'],
            'source': deepcopy(point['source']), 'ownEpoch': flow['ownEpoch'],
        }
        previous = flow['own']
        if previous is not None and point_time < previous['receivedAt']:
            raise ValueError('own position time regressed')
        changed = candidate != previous
        flow['own'] = candidate
        return changed

    def record_contact(self, flow_id, observation, received_at, ordinal, frame=None):
        now = _time(received_at)
        flow = self._flows.get(flow_id)
        entity = observation['entityId']
        if (flow is None or entity not in flow['contacts'] or entity == flow['ownId']
                or flow['locationInvalid']):
            return False
        coordinates = _xyz(observation['coordinates'])
        if now < flow['contacts'][entity]['admittedAt']:
            raise ValueError('contact position predates current admission')
        source = deepcopy(observation['source'])
        source_time = source.get('receivedAt')
        if source_time is not None and _time(source_time) != now:
            raise ValueError('source and observation time disagree')
        previous = flow['positions'].get(entity)
        if previous and now < previous['receivedAt']:
            raise ValueError('contact position time regressed')
        source.update(receivedAt=now, sourceOrdinal=ordinal, frame=frame)
        contact = flow['contacts'][entity]
        flow['positions'][entity] = {
            'entityId': entity, 'coordinates': coordinates, 'mapId': flow['mapId'],
            'receivedAt': now, 'observationKind': observation['observationKind'],
            'source': source, 'contactKey': contact['key'],
            'appearanceSequence': contact['appearanceSequence'],
        }
        return True  # Identical XYZ received again is still a new observation.

    def contact_position(self, flow_id, entity):
        return deepcopy(self._flows.get(flow_id, {}).get('positions', {}).get(entity))

    def own_position(self, flow_id):
        return deepcopy(self._flows.get(flow_id, {}).get('own'))

    def pairs(self, flow_id, at, entity_id=None):
        now = _time(at)
        flow = self._flows.get(flow_id)
        if flow is None:
            return []
        rows = []
        selected = (sorted(flow['contacts'].items()) if entity_id is None else
                    [(entity_id, flow['contacts'][entity_id])]
                    if entity_id in flow['contacts'] else [])
        for entity, contact in selected:
            own, other = flow['own'], flow['positions'].get(entity)
            row = {
                'flowId': flow_id, 'contactKey': contact['key'], 'entityId': entity,
                'name': contact['name'], 'factionCode': contact['factionCode'],
                'lastAppearanceSequence': contact['appearanceSequence'],
                'ownEntityId': flow['ownId'], 'ownEpoch': flow['ownEpoch'],
                'evaluatedAt': now, 'status': 'missing_own_position',
                'mapStatus': 'unknown', 'distanceGameUnits': None,
                'distanceMetersVerified': None, 'currentDistanceMeters': None,
                'hypotheticalMetersAt100UnitsPerMeter': None,
                'ownAgeSeconds': now-own['receivedAt'] if own else None,
                'contactAgeSeconds': now-other['receivedAt'] if other else None,
                'receiptSeparationSeconds': abs(own['receivedAt']-other['receivedAt']) if own and other else None,
                'freshnessValidated': False,
                'ownPosition': deepcopy(own), 'contactPosition': deepcopy(other),
            }
            if own is None:
                pass
            elif other is None:
                row['status'] = 'missing_contact_position'
            elif min(row['ownAgeSeconds'], row['contactAgeSeconds']) < 0:
                row['status'] = 'future_position'
            elif own['mapId'] is not None and other['mapId'] is not None and own['mapId'] != other['mapId']:
                row['status'] = 'map_mismatch'
            else:
                distance = math.dist(tuple(own['coordinates'][a] for a in 'xyz'),
                                     tuple(other['coordinates'][a] for a in 'xyz'))
                if not math.isfinite(distance):
                    row['status'] = 'nonfinite_distance'
                else:
                    row.update(status='observation_geometry', distanceGameUnits=distance,
                               hypotheticalMetersAt100UnitsPerMeter=distance/100,
                               mapStatus='confirmed_equal' if own['mapId'] is not None and other['mapId'] is not None else 'same_flow_presence_context_only')
            rows.append(row)
        return rows
