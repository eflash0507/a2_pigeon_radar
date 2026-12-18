"""Local JSONL service. Npcap read-only; no raw capture persistence or game writes."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import time
from collections import OrderedDict
from pathlib import Path
from typing import Callable

from npcap_capture import CaptureError, Npcap
from packet_stream import PacketPipeline, RecordError
from player_protocol import ProtocolError, decode_player_record, verify_vendor
from player_roster import PlayerRoster, RosterLimitError
from interface_selection import SelectionError, select_interface


ALERT_SOUNDS = {
    1: str(Path(__file__).resolve().parent / 'sounds' / 'ely_appearance.wav'),
    2: str(Path(__file__).resolve().parent / 'sounds' / 'asmo_appearance.wav'),
}
# Windows SND_FILENAME | SND_ASYNC | SND_NODEFAULT: no alias fallback or queue.
ALERT_FLAGS = 0x00020003
MAX_FORMAT_FAILURES = 3
STABLE_CAPTURE_SECONDS = 30


class IncompatibleProtocol(RuntimeError):
    code = 'aion_protocol_incompatible'


def play_windows_sound(sound, flags):
    """Import the Windows-only module only when an audio operation is requested."""
    import winsound
    winsound.PlaySound(sound, flags)


class OutputPump:
    """Coalesce snapshots/status while a pipe is slow; at most 5 pending messages."""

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
        play_sound=play_windows_sound, monotonic=time.monotonic, distance_observer_factory=None,
        pvp_decoder=None,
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
        self._auto_side = False
        self._origin_file = None
        self._home_server = None
        self.stop_event = threading.Event()
        self.worker = None
        self.revision = 0
        self.last_status = None
        self.closed = False
        self.integrity_valid = None
        self.capture_library = None
        self.device = None
        self._monotonic = monotonic
        self._stable_since = None
        self._format_failures = 0
        self._pvp = None
        if pvp_decoder is not None:
            from pvp_history import PvpHistory
            self._pvp = PvpHistory(self.roster, emit, pvp_decoder)
        self._distance_enabled = distance_observer_factory is not None
        self._distance_observer = None
        if distance_observer_factory is not None:
            try:
                self._distance_observer = distance_observer_factory(self.roster)
            except Exception:
                pass  # Optional diagnostic initialization cannot stop detection.

    def enable_origin_cache(self, path):
        """Enable session-relative sides. Replays opt in with an isolated path."""
        self._auto_side = True
        self._origin_file = path
        self._home_server = None
        if path is None:
            return
        try:
            with path.open('rb') as source:
                raw = source.read(64)
            if len(raw) < 64:
                value = json.loads(raw)
                if type(value) is int and 0 < value <= 65535:
                    self._home_server = value
        except (OSError, ValueError):
            pass  # No trustworthy previous identity.

    def _remember_server(self, value):
        if type(value) is not int or not 0 < value <= 65535:
            self._home_server = None
            return
        if value == self._home_server:
            return
        self._home_server = value
        path = self._origin_file
        if path is None:
            return
        tmp = None
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
                tmp.write(str(value).encode('ascii'))
            os.replace(tmp.name, path)
        except OSError:
            # A read-only profile must not interrupt capture or the current match.
            if tmp is not None:
                try:
                    Path(tmp.name).unlink(missing_ok=True)
                except OSError:
                    pass

    def _history(self, method, *args):
        if self._pvp is not None:
            try:
                getattr(self._pvp, method)(*args)
            except Exception:
                # An optional observation must never reset the capture or contacts.
                pass

    def _distance(self, method, *args):
        observer = self._distance_observer
        if observer is None:
            return None
        try:
            return getattr(observer, method)(*args)
        except Exception:
            self._distance_observer = None
            try:
                observer.fail()
            except Exception:
                pass
            if method != 'enrich':
                self.snapshot()  # Remove any previously published distances.
            return None

    def status(self, status, code=None, device=None):
        value = (status, code, device)
        if value == self.last_status:
            return
        self.last_status = value
        self._distance('state', status, code, device)
        message = {'type': 'status', 'status': status}
        if code:
            message['code'] = code
        if device is not None:
            message['device'] = device
        self.emit(message)

    def snapshot(self):
        self.revision += 1
        players = self.roster.snapshot()
        enriched = self._distance('enrich', players)
        if enriched is None and self._distance_enabled:
            unavailable = {'approximateMeters': None, 'ownAgeSeconds': None,
                           'contactAgeSeconds': None, 'state': 'invalid',
                           'observedAt': time.time(), 'ownSource': None,
                           'contactSource': None}
            enriched = [{**player, 'distance': dict(unavailable)} for player in players]
        rows = players if enriched is None else enriched
        if self._pvp is not None:
            self._pvp.players = rows
        self.emit({'type': 'snapshot', 'revision': self.revision, 'players': rows})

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

    def start(self, device=None, *, auto=False):
        if type(auto) is not bool or (
            auto and device is not None
        ) or (not auto and (
            not isinstance(device, str) or not device or len(device) > 1024 or '\0' in device
        )):
            self.status('error', 'invalid_command')
            return
        if not self.stop(report=False):
            return
        adapters = self.interfaces()
        if adapters is None:
            return
        if not auto and device not in {item['id'] for item in adapters}:
            self.status('error', 'device_unavailable')
            return
        self.stop_event.clear()
        self.device = device
        self._stable_since = None
        self._format_failures = 0
        self.status('waiting', 'auto_detecting' if auto else None)
        self.worker = threading.Thread(target=self._capture, args=(device, adapters if auto else None),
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
        if self.stop_event.is_set():
            return
        should_alert = False
        invalidate_sound = False
        try:
            if self._auto_side and opcode in ('33 36', '45 36'):
                event = decode_player_record(opcode, body, include_server=True)
            else:
                event = decode_player_record(opcode, body)
            # A bounded, framed record is proof of ongoing receipt; mere elapsed
            # waiting without records never replenishes the format budget.
            now = self._monotonic()
            if self._stable_since is None:
                # Another synchronized flow can remain healthy after one reset;
                # it need not issue a second on_sync to begin a stable interval.
                self._stable_since = now
            elif now - self._stable_since >= STABLE_CAPTURE_SECONDS:
                self._format_failures = 0
            if event is None:
                own_changed = self.roster.observe_own_record(flow, opcode, body, timestamp)
                self._distance('record', flow, opcode, body, timestamp, event, own_changed)
                if opcode == '04 38':
                    self._history('effects', flow, opcode, body, timestamp, now)
                return
            is_upsert = event['type'] == 'upsert'
            was_present = is_upsert and self.roster.contains(flow, event['entityId'])
            changed = self.roster.apply(flow, event)
            own_changed = self.roster.observe_own_record(flow, opcode, body, timestamp, event)
            if self._auto_side:
                confirmed = own_changed and event['type'] == 'self'
                if confirmed:
                    self._remember_server(event.get('serverId'))
                if confirmed or 'abyssServerId' in event:
                    revised = self.roster.orient_abyss(flow, event, self._home_server)
                    if revised:
                        changed = True
                        for contact in revised:
                            self._history('event', flow, {'type': 'upsert', **contact}, now)
            self._distance('record', flow, opcode, body, timestamp, event, own_changed)
            if self._pvp is not None and event['type'] != 'activity':
                self._history('event', flow, event, now)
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
        except ProtocolError as error:
            # PacketPipeline catches this only around the affected TCP receive,
            # discards that generation and calls _reset. Do not mask an internal
            # bug or a local JSONL error as an unknown game packet.
            raise RecordError('aion_protocol_error') from error
        except RosterLimitError as error:
            raise CaptureError('roster capacity exceeded', 'capacity_exceeded') from error
        # Keep audio outside the protocol exception handler and before JSONL
        # coalescence can erase a short-lived addition from the visible list.
        if invalidate_sound:
            self._sound(None, 0)
        elif should_alert:
            self._sound(ALERT_SOUNDS[event['factionCode']], ALERT_FLAGS)

    def _reset(self, flow, reason):
        changed = self.roster.reset(flow, reason)
        self._distance('reset', flow)
        self._history('reset', flow)
        if changed:
            self.snapshot()
        self._sound(None, 0)
        self._stable_since = None
        if reason == 'aion_protocol_error':
            self._format_failures += 1
            if self._format_failures >= MAX_FORMAT_FAILURES:
                raise IncompatibleProtocol()
            self.status('syncing', 'aion_protocol_error')
            return
        if reason not in ('tcp_fin', 'tcp_reset', 'stop'):
            self.status('syncing')

    def _sync(self, flow):
        if self._stable_since is None:
            self._stable_since = self._monotonic()
        self.status('capturing', device=self.device)

    def _capture(self, device, auto_adapters=None):
        capture = None
        last_stats = 0
        try:
            if auto_adapters is not None:
                selection = select_interface(
                    self.capture_api(), auto_adapters, self.stop_event,
                    pipeline_factory=self.pipeline_factory,
                )
                if selection is None:
                    return
                self.device = selection.device
                capture, pipeline = selection.capture, selection.pipeline
                self._distance('start', self.device)
                # Keep the open handle, TCP state and original receipt times.
                selection.activate(on_record=self._record, on_reset=self._reset,
                                   on_sync=self._sync, stop_event=self.stop_event)
            else:
                capture = self.capture_api().open_live(device)
                self.device = device
                self._distance('start', self.device)
                pipeline = self.pipeline_factory(
                    on_record=self._record, on_reset=self._reset, on_sync=self._sync)
                self.status('syncing')
            while not self.stop_event.is_set():
                packet = capture.next_packet()
                if packet is None:
                    pipeline.tick(time.time())
                    self.stop_event.wait(0.05)
                else:
                    timestamp, data = packet
                    pipeline.feed(data, capture.linktype, timestamp)
                if self._pvp is not None:
                    self._history('tick', self._monotonic())
                if self._distance('tick'):
                    self.snapshot()
                if hasattr(capture, 'stats'):
                    # Check once per interval, never once for every packet.
                    now = time.monotonic()
                    if now - last_stats >= 5:
                        last_stats = now
                        stats = capture.stats()
                        dropped = stats.get('dropped', stats.get('ps_drop', 0))
                        if dropped or stats.get('interface_dropped', 0):
                            raise CaptureError('capture packets lost', 'capture_failed')
        except (SelectionError, IncompatibleProtocol) as error:
            self._history('reset')
            self.roster.clear()
            self._distance('clear')
            self.snapshot()
            self._sound(None, 0)
            if not self.stop_event.is_set():
                self.status('stopped', error.code)
        except Exception as error:
            self._history('reset')
            self.roster.clear()
            self._distance('clear')
            self.snapshot()
            self._sound(None, 0)
            if not self.stop_event.is_set():
                fallback = ('capture_permission' if isinstance(error, PermissionError)
                            else 'capture_failed' if isinstance(error, OSError) else 'service_error')
                code = getattr(error, 'code', fallback)
                if code == 'capture_error':
                    code = 'capture_failed'
                self.status('error', code)
        finally:
            try:
                if capture is not None:
                    capture.close()
            finally:
                self._distance('stop')

    def stop(self, report=True):
        self.stop_event.set()
        if self.worker is not None:
            self.worker.join(timeout=3)
            if self.worker.is_alive():
                self._sound(None, 0)
                self.status('error', 'capture_failed')
                return False
            self.worker = None
        # A record already in flight cannot start audio after this cancellation:
        # the worker has joined, and any later callback sees stop_event set.
        self._sound(None, 0)
        self._history('reset')
        self.roster.clear()
        self._distance('clear')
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
            self.start(value.get('device'), auto=value.get('auto', False))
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


def main(service_factory=RadarService):
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stdin.reconfigure(encoding='utf-8')
    pump = OutputPump(sys.stdout)
    service = service_factory(pump.send)
    profile = os.environ.get('LOCALAPPDATA')
    service.enable_origin_cache(
        Path(profile) / 'A2 pigeon radar' / 'origin_server.json' if profile else None
    )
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


def packaged_service(emit):
    from pvp_effects import decode_additional
    return RadarService(emit, pvp_decoder=decode_additional)


if __name__ == '__main__':
    main(packaged_service)
