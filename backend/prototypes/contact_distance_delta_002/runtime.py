"""User-started passive reader; standalone tests retain their bounded duration."""
from __future__ import annotations

import math
import threading
import time

try:
    from .bindings import load
    from .model import DistanceModel
except ImportError:
    from bindings import load
    from model import DistanceModel


class Controller:
    def __init__(self, dependencies=None, *, clock=time.time, monotonic=time.monotonic, duration=600):
        if duration is not None and (type(duration) not in (int, float)
                                     or not math.isfinite(duration) or not 0 < duration <= 600):
            raise ValueError('test duration must be None or in (0, 600] seconds')
        self.deps = dependencies or load()
        self.model = DistanceModel(self.deps)
        self._clock, self._monotonic, self._duration = clock, monotonic, duration
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._worker = None
        self._api = None
        self._adapters = []
        self._running = False
        self._closed = False
        self._failures = 0
        self._status = 'Prêt — aucune lecture réseau démarrée'
        self._error = None

    def interfaces(self):
        with self._lock:
            if self._closed:
                return []
            try:
                if self._api is None:
                    self._api = self.deps.Npcap()
                self._adapters = self._api.interfaces()
                return [dict(row) for row in self._adapters]
            except Exception as error:
                self._error = str(error)
                self._status = 'Interfaces indisponibles'
                self._adapters = []
                return []

    def start(self, device):
        with self._lock:
            if self._closed or (self._worker is not None and self._worker.is_alive()):
                return False
            if not isinstance(device, str) or device not in {row['id'] for row in self._adapters}:
                self._error = 'Choisir une interface réseau dans la liste.'
                return False
            self.model = DistanceModel(self.deps)
            self._stop.clear()
            self._failures = 0
            self._running, self._error = True, None
            self._status = ('Synchronisation' if self._duration is None else
                            'Synchronisation — test limité à 10 minutes')
            self._worker = threading.Thread(target=self._run, args=(device,), name='distance-test', daemon=True)
            self._worker.start()
            return True

    def _record(self, flow, opcode, body, timestamp):
        if self._stop.is_set():
            return
        try:
            self.model.record(flow, opcode, body, timestamp)
        except self.deps.ProtocolError as error:
            raise self.deps.RecordError('aion_protocol_error') from error

    def _reset(self, flow, reason):
        self.model.reset(flow, reason)
        if reason == 'aion_protocol_error':
            self._failures += 1
            if self._failures >= 3:
                raise self.deps.CaptureError('Trois formats rejetés : test arrêté.', 'aion_protocol_incompatible')
        if reason not in ('tcp_fin', 'tcp_reset', 'stop'):
            self._status = 'Resynchronisation'

    def _sync(self, flow):
        self._status = 'Lecture active — distances entre dernières positions reçues'

    def _run(self, device):
        capture = None
        expired = False
        deadline = None if self._duration is None else self._monotonic()+self._duration
        next_stats = self._monotonic()+5
        try:
            capture = self._api.open_live(device)
            pipeline = self.deps.PacketPipeline(self._record, self._reset, self._sync)
            while not self._stop.is_set():
                if deadline is not None and self._monotonic() >= deadline:
                    expired = True
                    break
                packet = capture.next_packet()
                with self._lock:
                    if self._stop.is_set():
                        break
                    if packet is None:
                        pipeline.tick(self._clock())
                    else:
                        timestamp, data = packet
                        pipeline.feed(data, capture.linktype, timestamp)
                if packet is None:
                    self._stop.wait(.05)
                now = self._monotonic()
                if now >= next_stats:
                    next_stats = now+5
                    counters = capture.stats()
                    if counters.get('dropped', 0) or counters.get('interface_dropped', 0):
                        raise self.deps.CaptureError('Perte de paquets : test arrêté.', 'capture_failed')
        except Exception as error:
            with self._lock:
                if not self._stop.is_set():
                    self._error = str(error) or type(error).__name__
                    self._status = 'Test interrompu'
        finally:
            try:
                if capture is not None:
                    capture.close()
            except Exception as error:
                with self._lock:
                    self._error = 'Fermeture de la lecture réseau : '+(str(error) or type(error).__name__)
                    self._status = 'Test interrompu'
            finally:
                with self._lock:
                    self.model.clear()
                    self._running = False
                    if self._error is None:
                        self._status = 'Test terminé (limite de 10 minutes)' if expired else 'Arrêté'

    def stop(self):
        self._stop.set()
        worker = self._worker
        if worker is not None:
            worker.join(timeout=3)
            if worker.is_alive():
                with self._lock:
                    self._error = 'Arrêt en cours : ne pas redémarrer le test.'
                return False
        with self._lock:
            self._worker = None
            self._running = False
            self.model.clear()
            if self._error is None:
                self._status = 'Arrêté'
        return True

    def close(self):
        if not self.stop():
            return False
        with self._lock:
            if self._api is not None:
                self._api.close()
                self._api = None
            self._closed = True
        return True

    def view(self):
        with self._lock:
            return {**self.model.view(self._clock()),'running':self._running,
                    'status':self._status,'error':self._error}
