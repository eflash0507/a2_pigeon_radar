"""Independent POC acquisition; one measurement source for badges and inspector."""
from __future__ import annotations

import json
from math import isfinite
import os
from pathlib import Path
import sys
import time

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    from .bindings import load
    from .autonomous_acquisition import AutonomousAcquisition, AppearanceReceipts, contact_key
except ImportError:
    from bindings import load
    from autonomous_acquisition import AutonomousAcquisition, AppearanceReceipts, contact_key

MAX_BYTES = 1_048_576
INTERVAL = .25
MAX_RECEIPT_SKEW_US = 10_000


def _unique_appearances(rows, receipts):
    """Same connection and exact body. Ambiguous occurrences cannot be paired."""
    index = {}
    for row in rows:
        key = contact_key(row)
        proof = receipts.get(key)
        if proof is not None:
            endpoint, timestamp, digest = proof
            token = endpoint, digest
            if token in index or not isfinite(timestamp):
                index[token] = None
            else:
                index[token] = key, round(timestamp * 1_000_000), row
    return index


class SharedDistanceObserver:
    def __init__(self, roster, output, *, dependencies=None, clock=time.time,
                 monotonic=time.monotonic, acquisition_factory=AutonomousAcquisition):
        self.roster = roster
        self.dependencies = dependencies or load()
        self.output = Path(output)
        if not self.output.is_absolute():
            raise ValueError('Absolute diagnostic output path required')
        self._clock, self._monotonic = clock, monotonic
        self._factory = acquisition_factory
        self._acquisition = None
        self._main_receipts = AppearanceReceipts()
        self._poc_receipts = {}
        self._links = {}
        self._altitudes = {}
        self._next_publish = 0
        self._file_error = None
        self._last = self._empty('Prêt — démarrer le radar pour lancer le POC')
        self._document = None

    @staticmethod
    def _empty(status, error=None):
        return dict(running=False, status=status, error=error, own=[], contacts=[],
                    stats={}, warning=None)

    def start(self, device):
        # Called only after the user starts and the actual interface is known.
        if self._acquisition is not None:
            return
        self._acquisition = self._factory(self.dependencies, clock=self._clock,
                                          monotonic=self._monotonic)
        self._acquisition.start(device)
        self._publish()

    def stop(self):
        acquisition = self._acquisition
        if acquisition is not None:
            if not acquisition.close():
                raise RuntimeError('Le lecteur autonome est encore en cours de fermeture.')
            self._last, _ = acquisition.view()
            self._last.pop('_altitudes', None)
            self._acquisition = None
        self._poc_receipts.clear()
        self._links.clear()
        self._altitudes.clear()
        self._main_receipts.items.clear()
        self._publish()

    def clear(self):
        self.stop()

    def record(self, flow, opcode, body, timestamp, event, own_changed):
        # Never feed main-reader records into the POC. Only keep join evidence.
        self._main_receipts.record(self.roster, flow, opcode, body, timestamp, event)

    def reset(self, flow):
        # A primary-reader reset cannot erase the autonomous reader's own state.
        self._main_receipts.reset(flow)
        self._publish()

    def state(self, status, code=None, device=None):
        # The inspector reports the POC status, not the primary capture status.
        self._publish()

    def fail(self):
        try:
            self.stop()
        finally:
            self._last = self._empty('Test de distance interrompu',
                                    'Acquisition autonome indisponible ; détection conservée.')
            self._document = None
            if self._acquisition is None:
                self._publish()

    def _publish(self):
        if self._acquisition is not None:
            view, receipts = self._acquisition.view()
            if view.pop('_busy', False):
                # Keep the actual publication time: UI ages continue advancing
                # and the existing 3-second freshness limit still applies.
                return
            self._altitudes = view.pop('_altitudes', {})
            self._last, self._poc_receipts = view, receipts
        if len(self._last['contacts']) > 2048 or len(self._last['own']) > 64:
            raise ValueError('Diagnostic capacity exceeded')
        self._document = {'schemaVersion': 1, 'observedAt': self._clock(),
                          **self._last, 'warning': self._file_error or self._last['warning']}
        data = json.dumps(self._document, ensure_ascii=False, allow_nan=False,
                          separators=(',', ':')).encode('utf-8')
        if len(data) > MAX_BYTES:
            raise ValueError('Diagnostic output exceeds 1 MiB')
        temporary = self.output.with_name(self.output.name + '.tmp')
        try:
            self.output.parent.mkdir(parents=True, exist_ok=True)
            temporary.write_bytes(data)
            os.replace(temporary, self.output)
            self._file_error = None
        except OSError:
            self._file_error = 'Vue de diagnostic momentanément indisponible.'

    def tick(self):
        now = self._monotonic()
        if now < self._next_publish:
            return False
        self._next_publish = now + INTERVAL
        self._publish()
        return True

    def _linked_rows(self, players, contacts):
        main = self._main_receipts.items
        # A reappearance on one reader must not borrow the other reader's old fix.
        self._links = {token: pair for token, pair in self._links.items()
                       if pair[0] in main or pair[1] in self._poc_receipts}
        other = _unique_appearances(contacts, self._poc_receipts)
        linked = {}
        for token, player in _unique_appearances(players, main).items():
            candidate = other.get(token)
            if not player or not candidate:
                continue
            main_key, main_us, _ = player
            contact, contact_us, row = candidate
            pair = main_key, contact
            if (abs(main_us - contact_us) <= MAX_RECEIPT_SKEW_US
                    and self._links.get(token, pair) == pair):
                self._links[token] = pair
                linked[main_key] = row
        return linked

    def enrich(self, players):
        self._main_receipts.prune(players)
        document = self._document or {'observedAt': self._clock(), **self._last}
        linked = self._linked_rows(players, document['contacts']) if document['running'] else {}
        result = []
        for player in players:
            row = linked.get(contact_key(player))
            distance = {name: row.get(name) if row else None for name in (
                'approximateMeters', 'ownAgeSeconds', 'contactAgeSeconds',
                'ownSource', 'contactSource')}
            distance.update(state=row['state'] if row else 'missing',
                            observedAt=document['observedAt'])
            if distance['state'] == 'recent':
                altitude = self._altitudes.get(contact_key(row))
                if altitude and document['observedAt'] < altitude['expiresAt']:
                    distance['altitude'] = altitude
            result.append({**player, 'distance': distance})
        return result


def main():
    from functools import partial
    deps = load()
    from radar_service import RadarService, main as service_main
    output = os.environ.get('A2_POSITION_TEST_OUTPUT')
    if not output:
        raise RuntimeError('A2_POSITION_TEST_OUTPUT is required for the local test')
    from pvp_effects import decode_additional as pvp_decoder
    from prototypes.contact_distance_delta_002.visual_xy import VisualXY
    from prototypes.visual_position.selection_ui import enable_dpi
    enable_dpi()
    factory = partial(AutonomousAcquisition, visual_factory=VisualXY)
    service_main(lambda emit: RadarService(
        emit, pvp_decoder=pvp_decoder,
        distance_observer_factory=lambda roster: SharedDistanceObserver(
            roster, output, dependencies=deps, acquisition_factory=factory)))


if __name__ == '__main__':
    main()
