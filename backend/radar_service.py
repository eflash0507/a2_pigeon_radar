"""Local JSONL service. Npcap read-only; no raw capture persistence or game writes."""
from __future__ import annotations

import json
import sys
import threading
import time
from collections import OrderedDict
from pathlib import Path
from typing import Callable

from npcap_capture import Npcap
from packet_stream import PacketPipeline
from player_protocol import decode_player_record, verify_vendor
from player_roster import PlayerRoster


ALERT_SOUNDS = {
    1: str(Path(__file__).resolve().parent / 'sounds' / 'ely_appearance.wav'),
    2: str(Path(__file__).resolve().parent / 'sounds' / 'asmo_appearance.wav'),
}
# Windows SND_FILENAME | SND_ASYNC | SND_NODEFAULT: no alias fallback or queue.
ALERT_FLAGS = 0x00020003


def play_windows_sound(sound, flags):
    """Import the Windows-only module only when an audio operation is requested."""
    import winsound
    winsound.PlaySound(sound, flags)


class OutputPump:
    """Coalesce snapshots/status while a pipe is slow; at most 4 pending messages."""

    def __init__(self, stream):
        self.stream = stream
        self.pending = OrderedDict()
        self.condition = threading.Condition()
        self.closed = False
        self.thread = threading.Thread(target=self._run, name='radar-output', daemon=True)
        self.thread.start()

    def send(self, message):
        with self.condition:
            if self.closed:
                return
            kind = message['type']
            self.pending.pop(kind, None)
            self.pending[kind] = {'schemaVersion': 1, **message}
            self.condition.notify()

    def _run(self):
        while True:
            with self.condition:
                self.condition.wait_for(lambda: self.pending or self.closed)
                if not self.pending:
                    return
                _, message = self.pending.popitem(last=False)
            try:
                line = json.dumps(message, ensure_ascii=False, separators=(',', ':'))
                if len(line.encode('utf-8')) > 1_048_576:
                    line = '{"schemaVersion":1,"type":"status","status":"error","code":"capacity_exceeded"}'
                self.stream.write(line + '\n')
                self.stream.flush()
            except (OSError, ValueError):
                with self.condition:
                    self.closed = True
                    self.pending.clear()
                    self.condition.notify_all()
                return

    def close(self):
        with self.condition:
            self.closed = True
            self.condition.notify_all()
        self.thread.join(timeout=1)


class RadarService:
    def __init__(
        self, emit: Callable, capture_factory=Npcap, pipeline_factory=PacketPipeline,
        play_sound=play_windows_sound,
    ):
        self.emit = emit
        self.capture_factory = capture_factory
        self.pipeline_factory = pipeline_factory
        self.play_sound = play_sound
        self._audio_error_reported = False
        self._audio_lock = threading.Lock()
        self._sound_enabled = {1: True, 2: True}
        self._last_sound_faction = None
        self.roster = PlayerRoster()
        self.stop_event = threading.Event()
        self.worker = None
        self.revision = 0
        self.last_status = None
        self.closed = False
        self.integrity_valid = None
        self.capture_library = None

    def status(self, status, code=None):
        value = (status, code)
        if value == self.last_status:
            return
        self.last_status = value
        message = {'type': 'status', 'status': status}
        if code:
            message['code'] = code
        self.emit(message)

    def snapshot(self):
        self.revision += 1
        self.emit({'type': 'snapshot', 'revision': self.revision,
                   'players': self.roster.snapshot()})

    def initialize(self):
        self.snapshot()
        if self.check_integrity():
            self.status('idle')

    def check_integrity(self):
        if self.integrity_valid is None:
            try:
                verify_vendor()
                self.integrity_valid = True
            except Exception:
                self.integrity_valid = False
        if not self.integrity_valid:
            self.status('error', 'vendor_integrity_error')
        return self.integrity_valid

    def interfaces(self):
        if not self.check_integrity():
            return None
        try:
            adapters = self.capture_api().interfaces()
            self.emit({'type': 'interfaces', 'adapters': adapters})
            return adapters
        except Exception as error:
            self.emit({'type': 'interfaces', 'adapters': []})
            self.status('error', getattr(error, 'code', 'npcap_unavailable'))
            return None

    def capture_api(self):
        if self.capture_library is None:
            self.capture_library = self.capture_factory()
        return self.capture_library

    def start(self, device):
        if not isinstance(device, str) or not device or len(device) > 1024:
            self.status('error', 'invalid_command')
            return
        if not self.stop(report=False):
            return
        adapters = self.interfaces()
        if adapters is None:
            return
        if device not in {item['id'] for item in adapters}:
            self.status('error', 'device_unavailable')
            return
        self.stop_event.clear()
        self.status('waiting')
        self.worker = threading.Thread(target=self._capture, args=(device,),
                                       name='radar-capture', daemon=True)
        self.worker.start()

    def _sound(self, sound, flags):
        # All Windows audio calls share this lock with preference changes.
        with self._audio_lock:
            faction = next((code for code, path in ALERT_SOUNDS.items() if sound == path), None)
            if faction is not None and (self.stop_event.is_set() or not self._sound_enabled[faction]):
                return False
            return self._sound_locked(sound, flags, faction)

    def _sound_locked(self, sound, flags, faction=None):
        """Caller holds _audio_lock; failure never escapes into protocol handling."""
        try:
            self.play_sound(sound, flags)
            # Last accepted launch only: no claim about physical audibility or
            # a completion callback. A cancellation/unrelated sound clears it.
            self._last_sound_faction = faction
            return True
        except Exception:
            # Audio failure never escapes into protocol handling or clears players.
            if not self._audio_error_reported:
                self._audio_error_reported = True
                try:
                    print('radar: audio output unavailable', file=sys.stderr, flush=True)
                except Exception:
                    pass
            return False

    def set_sound_settings(self, ely_enabled, asmo_enabled):
        if type(ely_enabled) is not bool or type(asmo_enabled) is not bool:
            self.status('error', 'invalid_command')
            return False
        with self._audio_lock:
            self._sound_enabled = {1: ely_enabled, 2: asmo_enabled}
            current = self._last_sound_faction
            if current is not None and not self._sound_enabled[current]:
                self._sound_locked(None, 0)
            # Acknowledgement follows the complete update and any cancellation.
            # Only future admissions consult these values; never replay a roster.
            self.emit({'type': 'sound_settings', 'elyEnabled': ely_enabled,
                       'asmoEnabled': asmo_enabled})
        return True

    def _record(self, flow, opcode, body, timestamp):
        should_alert = False
        invalidate_sound = False
        try:
            event = decode_player_record(opcode, body)
            if event is None:
                return
            is_upsert = event['type'] == 'upsert'
            was_present = is_upsert and self.roster.contains(flow, event['entityId'])
            changed = self.roster.apply(flow, event)
            should_alert = (
                is_upsert and changed and not was_present
                and event['factionCode'] in (1, 2)
                and self.roster.contains(flow, event['entityId'])
            )
            # Conservatively cancel on every validated own identity, without
            # introducing a second cache just to detect changes of own entity.
            invalidate_sound = event['type'] in ('self', 'reset')
            if changed:
                self.snapshot()
        except Exception as error:
            self.roster.reset(flow, 'protocol_error')
            self.snapshot()
            code = 'capacity_exceeded' if type(error).__name__ == 'RosterLimitError' else 'protocol_error'
            self.status('error', code)
            self._sound(None, 0)
            return
        # Keep audio outside the protocol exception handler and before JSONL
        # coalescence can erase a short-lived addition from the visible list.
        if invalidate_sound:
            self._sound(None, 0)
        elif should_alert:
            self._sound(ALERT_SOUNDS[event['factionCode']], ALERT_FLAGS)

    def _reset(self, flow, reason):
        if self.roster.reset(flow, reason):
            self.snapshot()
        self._sound(None, 0)
        if reason not in ('tcp_fin', 'tcp_reset', 'stop'):
            self.status('syncing')

    def _capture(self, device):
        capture = None
        last_stats = 0
        try:
            capture = self.capture_api().open_live(device)
            pipeline = self.pipeline_factory(
                on_record=self._record, on_reset=self._reset,
                on_sync=lambda flow: self.status('capturing'))
            self.status('syncing')
            while not self.stop_event.is_set():
                packet = capture.next_packet()
                if packet is None:
                    pipeline.tick(time.time())
                    self.stop_event.wait(0.05)
                else:
                    timestamp, data = packet
                    pipeline.feed(data, capture.linktype, timestamp)
                if hasattr(capture, 'stats'):
                    # Check once per interval, never once for every packet.
                    now = time.monotonic()
                    if now - last_stats >= 5:
                        last_stats = now
                        stats = capture.stats()
                        dropped = stats.get('dropped', stats.get('ps_drop', 0))
                        if dropped or stats.get('interface_dropped', 0):
                            raise RuntimeError('capture packets lost')
        except Exception as error:
            self.roster.clear()
            self.snapshot()
            self._sound(None, 0)
            if not self.stop_event.is_set():
                code = getattr(error, 'code', 'capture_permission' if isinstance(error, PermissionError) else 'capture_error')
                self.status('error', code)
        finally:
            if capture is not None:
                capture.close()

    def stop(self, report=True):
        self.stop_event.set()
        if self.worker is not None:
            self.worker.join(timeout=3)
            if self.worker.is_alive():
                self._sound(None, 0)
                self.status('error', 'capture_error')
                return False
            self.worker = None
        # A record already in flight cannot start audio after this cancellation:
        # the worker has joined, and any later callback sees stop_event set.
        self._sound(None, 0)
        self.roster.clear()
        self.snapshot()
        if report:
            self.status('stopped')
        return True

    def command(self, value):
        if not isinstance(value, dict):
            self.status('error', 'invalid_command')
            return
        command = value.get('command')
        if command == 'interfaces':
            self.interfaces()
        elif command == 'sound_settings':
            self.set_sound_settings(value.get('elyEnabled'), value.get('asmoEnabled'))
        elif command == 'start':
            self.start(value.get('device'))
        elif command == 'stop':
            self.stop()
        elif command == 'quit':
            self.close()
        else:
            self.status('error', 'invalid_command')

    def close(self):
        if not self.closed:
            self.stop()
            if self.capture_library is not None and hasattr(self.capture_library, 'close'):
                self.capture_library.close()
            self.closed = True


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stdin.reconfigure(encoding='utf-8')
    pump = OutputPump(sys.stdout)
    service = RadarService(pump.send)
    try:
        service.initialize()
        while not service.closed and not pump.closed:
            line = sys.stdin.readline(4097)
            if not line:
                break
            if len(line) > 4096:
                service.status('error', 'invalid_command')
                break
            try:
                value = json.loads(line)
            except (ValueError, RecursionError):
                service.status('error', 'invalid_command')
                continue
            service.command(value)
    finally:
        service.close()
        pump.close()


if __name__ == '__main__':
    main()
