"""Read-only diagnostic of the autonomous POC's bounded, latest shared view."""
from __future__ import annotations

import json
import math
from pathlib import Path
import time

MAX_BYTES = 1_048_576
MAX_AGE = 3.0


def number(value):
    return type(value) in (int, float) and math.isfinite(value)


def empty(status, error=None):
    return {'running': False, 'status': status, 'error': error, 'own': [],
            'contacts': [], 'stats': {}, 'warning': None}


class SharedViewController:
    read_only = True

    def __init__(self, path, *, clock=time.time):
        self.path = Path(path)
        if not self.path.is_absolute():
            raise ValueError('Absolute shared snapshot path required')
        self.clock = clock

    def interfaces(self):
        return []

    def start(self, device=None):
        return False

    def stop(self):
        return False

    def close(self):
        # Closing the inspector must never stop the radar or remove its view.
        return True

    def view(self):
        try:
            with self.path.open('rb') as stream:
                raw = stream.read(MAX_BYTES + 1)
            if len(raw) > MAX_BYTES:
                raise ValueError('Shared view too large')
            value = json.loads(raw)
            if not isinstance(value, dict) or type(value.get('schemaVersion')) is not int or value['schemaVersion'] != 1:
                raise ValueError('Unknown shared view schema')
            at = value.get('observedAt')
            now = self.clock()
            if not number(at) or not number(now):
                raise ValueError('Invalid shared view clock')
            elapsed = now - at
            if not 0 <= elapsed <= MAX_AGE:
                return empty('Mesures du POC indisponibles — acquisition arrêtée ou source ancienne')
            if type(value.get('running')) is not bool:
                raise ValueError('Invalid running flag')
            status = value.get('status')
            error = value.get('error')
            if not isinstance(status, str) or len(status) > 1024 or (error is not None and not isinstance(error, str)):
                raise ValueError('Invalid status')
            if not value['running']:
                return empty(status, error)
            own, rows = value.get('own'), value.get('contacts')
            if not isinstance(own, list) or len(own) > 64 or not isinstance(rows, list) or len(rows) > 2048:
                raise ValueError('Invalid shared view size')
            seen = set()
            for row in rows:
                if not isinstance(row, dict):
                    raise ValueError('Invalid contact')
                key, state = row.get('key'), row.get('state')
                if not isinstance(key, str) or not 0 < len(key) <= 512 or key in seen:
                    raise ValueError('Invalid or duplicate contact key')
                seen.add(key)
                if state not in ('recent', 'old', 'missing', 'invalid'):
                    raise ValueError('Invalid point state')
                for field in ('approximateMeters', 'distanceGameUnits', 'ownAgeSeconds', 'contactAgeSeconds'):
                    item = row.get(field)
                    if item is not None and (not number(item) or item < 0):
                        raise ValueError('Invalid shared measurement')
                for field in ('ownAgeSeconds', 'contactAgeSeconds'):
                    if row.get(field) is not None:
                        row[field] += elapsed
                if state in ('recent', 'old'):
                    if any(row.get(field) is None for field in ('approximateMeters', 'ownAgeSeconds', 'contactAgeSeconds')):
                        raise ValueError('Incomplete shared measurement')
                    row['state'] = 'old' if state == 'old' or max(row['ownAgeSeconds'], row['contactAgeSeconds']) >= 2 else 'recent'
            for point in own:
                if not isinstance(point, dict):
                    raise ValueError('Invalid own observation')
                age = point.get('ageSeconds')
                if age is not None:
                    if not number(age) or age < 0:
                        raise ValueError('Invalid own observation age')
                    point['ageSeconds'] += elapsed
                xyz = point.get('coordinates')
                if xyz is not None and (not isinstance(xyz, dict) or not all(number(xyz.get(axis)) for axis in ('x', 'y', 'z'))):
                    raise ValueError('Invalid coordinates')
            return value
        except FileNotFoundError:
            return empty('En attente des mesures du POC — démarrer depuis le radar')
        except (OSError, ValueError, TypeError, RecursionError):
            return empty('Mesures du POC indisponibles', 'Vue partagée absente ou invalide ; la détection reste indépendante.')
