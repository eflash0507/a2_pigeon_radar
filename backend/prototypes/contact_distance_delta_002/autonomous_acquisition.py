"""Persistent integrated Controller, with read-only appearance receipts for joining.

Each capture owns its model and local generations. Only an identical captured
appearance (endpoints, receipt time, bytes) may link those independent keys.
Optional visual projection affects only the published copy.
"""
from __future__ import annotations

from hashlib import sha256
from math import isfinite
import threading
import time
from types import SimpleNamespace

try:
    from .runtime import Controller
except ImportError:
    from runtime import Controller


def contact_key(row):
    return row['key'], row['lastAppearanceSequence']


def _altitudes(model, contacts):
    # Read before XY can replace the age of the character's horizontal fix.
    recent = {contact_key(row) for row in contacts if row['state'] == 'recent'}
    result = {}
    if not recent:
        return result
    for cached in model._rows.values():
        for pair in cached.values():
            key = pair['contactKey'], pair['lastAppearanceSequence']
            if key not in recent or pair['status'] != 'observation_geometry':
                continue
            try:
                own, other = pair['ownPosition'], pair['contactPosition']
                z, target = own['coordinates']['z'], other['coordinates']['z']
                if type(z) not in (int, float) or type(target) not in (int, float):
                    continue
                delta = target - z
                expires = min(own['receivedAt'], other['receivedAt']) + 2
                if isfinite(delta) and isfinite(expires) and abs(delta) > 200:
                    result[key] = dict(direction='up' if delta > 0 else 'down',
                                       expiresAt=expires)
            except (KeyError, TypeError, OverflowError):
                continue  # An unusable height must never suppress a distance.
    return result


class AppearanceReceipts:
    def __init__(self):
        self.items = {}

    def prune(self, contacts):
        current = {contact_key(row) for row in contacts}
        self.items = {key: value for key, value in self.items.items() if key in current}

    def reset(self, flow):
        self.items = {key: value for key, value in self.items.items()
                      if not key[0].startswith(flow + '/')}

    def record(self, roster, flow, opcode, body, timestamp, event):
        if event is None or event['type'] not in ('upsert', 'self', 'remove', 'reset'):
            return
        contacts = roster.snapshot()
        self.prune(contacts)
        if opcode != '45 36' or event['type'] != 'upsert':
            return
        matches = [row for row in contacts if row['key'].startswith(flow + '/')
                   and row['entityId'] == event['entityId']]
        if len(matches) != 1:
            return
        endpoint, separator, generation = flow.rpartition('#')
        endpoint = endpoint if separator and generation.isdigit() else flow
        self.items[contact_key(matches[0])] = (endpoint, timestamp, sha256(body).hexdigest())


class AutonomousAcquisition:
    """The POC reader without a session deadline; the wrapper records provenance."""
    def __init__(self, dependencies, *, clock, monotonic, visual_factory=None):
        self.dependencies = dependencies
        self._monotonic = monotonic
        self.visual = None
        if visual_factory is not None:
            try:
                self.visual = visual_factory()
            except Exception:
                pass  # The 3D reader remains usable without the screen tracker.
        self.receipts = AppearanceReceipts()
        self.error = None
        self._closed = False
        self._cleanup_thread = None
        self._cleanup_lock = threading.Lock()
        wrapped = SimpleNamespace(**vars(dependencies))
        wrapped.PacketPipeline = self._pipeline
        self.controller = Controller(wrapped, clock=clock, monotonic=monotonic, duration=None)

    def _pipeline(self, on_record, on_reset, on_sync):
        def record(flow, opcode, body, timestamp):
            on_record(flow, opcode, body, timestamp)
            # Controller calls this under its RLock; model processing is complete.
            # Provenance failure must not change its capture or distance logic.
            try:
                if opcode in ('45 36', '33 36', '47 36', '21 36'):
                    event = self.dependencies.decode(opcode, body)
                    self.receipts.record(self.controller.model.roster, flow, opcode,
                                         body, timestamp, event)
            except Exception:
                self.receipts.reset(flow)
        def reset(flow, reason):
            self.receipts.reset(flow)
            on_reset(flow, reason)
        return self.dependencies.PacketPipeline(record, reset, on_sync)

    def start(self, device):
        self.controller.interfaces()
        if not self.controller.start(device):
            self.error = self.controller.view()['error'] or 'Démarrage du POC indisponible.'
            return False
        return True

    def view(self):
        # Atomic read across geometry and receipt keys; no access to the game.
        if not self.controller._lock.acquire(blocking=False):
            return (dict(running=False, status='Source momentanément indisponible',
                         error=self.error, own=[], contacts=[], stats={}, warning=None,
                         _busy=True), {})
        try:
            now = self._monotonic()
            view = self.controller.view()
            self.receipts.prune(view['contacts'])
            receipts = dict(self.receipts.items)
            view['_altitudes'] = _altitudes(self.controller.model, view['contacts'])
            if self.visual is not None:
                try:
                    inputs = self.visual.snapshot(self.controller.model, view, now)
                except Exception:
                    inputs = None, None, {}
        finally:
            self.controller._lock.release()
        if self.visual is not None:
            try:
                self.visual.update(view, inputs, self._monotonic())
            except Exception:
                self._close_visual()
                view['warning'] = 'Suivi XY interrompu · distance 3D'
        if self.error:
            view['error'] = self.error
        return view, receipts

    def _close_visual(self):
        if self.visual is not None:
            self.visual.close()
            self.visual = None

    def close(self):
        self._close_visual()
        self.controller._stop.set()
        if self._closed:
            return True
        worker = self.controller._worker
        if worker is not None and worker is not threading.current_thread():
            worker.join(timeout=.25)
        if self._finish_close():
            return True
        # Keep an owner for deferred cleanup even if the optional observer is
        # detached. Never close a capture handle beneath a running worker.
        with self._cleanup_lock:
            if self._cleanup_thread is None:
                self._cleanup_thread = threading.Thread(
                    target=self._cleanup, name='distance-test-cleanup', daemon=True)
                self._cleanup_thread.start()
        return self._closed

    def _finish_close(self):
        worker = self.controller._worker
        if worker is not None and worker.is_alive():
            return False
        if not self.controller._lock.acquire(blocking=False):
            return False
        try:
            worker = self.controller._worker
            if worker is not None and worker.is_alive():
                return False
            if not self._closed:
                self._closed = self.controller.close()
                if self._closed:
                    self.receipts.items.clear()
            return self._closed
        finally:
            self.controller._lock.release()

    def _cleanup(self):
        deadline = time.monotonic() + 600
        worker = self.controller._worker
        if worker is not None:
            worker.join(timeout=600)
            if worker.is_alive():
                return  # Native blocking cannot be safely interrupted here.
        if self.controller._lock.acquire(timeout=max(0, deadline-time.monotonic())):
            try:
                self._finish_close()
            finally:
                self.controller._lock.release()
