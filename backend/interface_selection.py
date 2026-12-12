"""Bounded passive interface selection, run only after an explicit start.

No device-name heuristics, packet persistence or player/audio side effects.
The winning handle and pipeline stay alive; validated callbacks preceding clock
confirmation are transferred exactly once. Native open/read calls themselves
remain subject to Npcap/driver scheduling, not a hard real-time guarantee.
"""
from __future__ import annotations

import time

from npcap_capture import CaptureError
from packet_stream import PacketPipeline, RecordError, StreamError

MAX_HANDLES = 4
MAX_CANDIDATES = 16
BATCH_SECONDS = 8.0
TOTAL_SECONDS = 32.0
PACKETS_PER_TURN = 32
MAX_EVENTS = 8192
MAX_EVENT_BYTES = 1_048_576


class SelectionError(RuntimeError):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


class SelectedInterface:
    """One temporary probe, or the selected capture awaiting activation."""

    def __init__(self, device, capture, pipeline_factory):
        self.device = device
        self.capture = capture
        self.events = []
        self.event_bytes = 0
        self.synced_flows = set()
        self.activated = False
        self.last_stats = None
        self.pipeline = pipeline_factory(
            on_record=lambda *args: self._event('record', args),
            on_reset=self._reset, on_sync=self._sync,
        )

    def _event(self, kind, args):
        # Include Python/container overhead conservatively, not only raw bodies.
        size = 256 + len(args[0]) + (len(args[2]) if kind == 'record' else 0)
        if len(self.events) >= MAX_EVENTS or self.event_bytes + size > MAX_EVENT_BYTES:
            raise SelectionError('auto_buffer_limit')
        self.events.append((kind, args))
        self.event_bytes += size

    def _sync(self, flow):
        self.synced_flows.add(flow)
        self._event('sync', (flow,))

    def _reset(self, flow, reason):
        self.synced_flows.discard(flow)
        self._event('reset', (flow, reason))

    def activate(self, *, on_record, on_reset, on_sync, stop_event):
        if self.activated:
            raise RuntimeError('selection already activated')
        self.activated = True
        self.pipeline.on_record = on_record
        self.pipeline.on_reset = on_reset
        self.pipeline.on_sync = on_sync
        rejected = set()
        callbacks = {'record': on_record, 'reset': on_reset, 'sync': on_sync}
        try:
            for kind, args in self.events:
                if stop_event.is_set():
                    return
                if args[0] in rejected:
                    continue
                try:
                    callbacks[kind](*args)
                except RecordError as error:
                    # Bytes buffered after a rejected identity cannot recreate
                    # this invalid epoch. Require a fresh clock synchronization.
                    rejected.add(args[0])
                    if not self.pipeline.reset_flow(args[0], str(error)):
                        on_reset(args[0], str(error))
        finally:
            self.events.clear()
            self.event_bytes = 0


def select_interface(api, adapters, stop_event, *, pipeline_factory=PacketPipeline,
                     clock=time.monotonic, receive_clock=time.time):
    """Return a retained unique candidate, None if cancelled, or a fixed error.

Four probes per batch; every peer gets one bounded turn before selecting a
unique synchronized candidate. If several peers confirm in that batch turn,
selection is ambiguous. Later batches are not opened after a successful one.
"""
    deadline = clock() + TOTAL_SECONDS
    probes = []
    retained = None
    opened_any = False
    permission_errors = False
    try:
        candidates = adapters[:MAX_CANDIDATES]
        for index in range(0, len(candidates), MAX_HANDLES):
            if stop_event.is_set() or clock() >= deadline:
                break
            batch_deadline = min(deadline, clock() + BATCH_SECONDS)
            for adapter in candidates[index:index + MAX_HANDLES]:
                if stop_event.is_set() or clock() >= batch_deadline:
                    break
                capture = None
                try:
                    capture = api.open_live(adapter['id'])
                    opened_any = True
                    probes.append(SelectedInterface(adapter['id'], capture, pipeline_factory))
                except CaptureError as error:
                    permission_errors |= error.code == 'capture_permission'
                    if capture is not None:
                        capture.close()
                    if error.code == 'npcap_unavailable':
                        raise
                except Exception:
                    if capture is not None:
                        capture.close()
                    raise
            while probes and not stop_event.is_set() and clock() < batch_deadline:
                read_any = False
                for probe in list(probes):
                    try:
                        for _ in range(PACKETS_PER_TURN):
                            if stop_event.is_set() or clock() >= batch_deadline:
                                break
                            packet = probe.capture.next_packet()
                            if packet is None:
                                probe.pipeline.tick(receive_clock())
                                break
                            read_any = True
                            timestamp, data = packet
                            probe.pipeline.feed(data, probe.capture.linktype, timestamp)
                        now = clock()
                        if hasattr(probe.capture, 'stats') and (
                            probe.last_stats is None or now - probe.last_stats >= 5
                        ):
                            probe.last_stats = now
                            stats = probe.capture.stats()
                            if stats.get('dropped') or stats.get('interface_dropped'):
                                raise SelectionError('auto_packet_loss')
                    except (CaptureError, StreamError, SelectionError) as error:
                        probe.capture.close()
                        probes.remove(probe)
                if stop_event.is_set():
                    return None
                confirmed = [probe for probe in probes if probe.synced_flows]
                if len(confirmed) > 1:
                    raise SelectionError('auto_ambiguous')
                if len(confirmed) == 1:
                    retained = confirmed[0]
                    return retained
                # Even a permanently busy stream yields and remains cancellable.
                stop_event.wait(0.001 if read_any else 0.05)
            for probe in probes:
                probe.capture.close()
            probes.clear()
        if stop_event.is_set():
            return None
        if not opened_any and permission_errors:
            raise CaptureError('Npcap denied interface access', 'capture_permission')
        raise SelectionError('auto_no_match')
    finally:
        for probe in probes:
            if probe is not retained:
                probe.capture.close()
