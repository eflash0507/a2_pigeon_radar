"""Small, read-only Npcap binding. No injection API or worker thread.

Windows LLP64 matters: timeval's two C longs are 32-bit even on Win64.
See https://npcap.com/guide/wpcap/pcap_next_ex.html and pcap_setnonblock.html.
The caller owns the capture thread and must close only after that thread stops.
"""
from __future__ import annotations

import ctypes as C
import os
from pathlib import Path
import threading


class CaptureError(RuntimeError):
    def __init__(self, message: str, code: str = "capture_error"):
        super().__init__(message)
        self.code = code


class _Timeval(C.Structure):
    _fields_ = [("tv_sec", C.c_int32), ("tv_usec", C.c_int32)]


class _Header(C.Structure):
    _fields_ = [("ts", _Timeval), ("caplen", C.c_uint32), ("length", C.c_uint32)]


class _Interface(C.Structure):
    pass


_Interface._fields_ = [
    ("next", C.POINTER(_Interface)), ("name", C.c_char_p),
    ("description", C.c_char_p), ("addresses", C.c_void_p), ("flags", C.c_uint32),
]


class _Bpf(C.Structure):
    _fields_ = [("length", C.c_uint32), ("instructions", C.c_void_p)]


class _Stats(C.Structure):
    # Windows pcap.h includes all six members even when only the first three
    # are meaningful to pcap_stats(). https://npcap.com/guide/npcap-api.html
    _fields_ = [("received", C.c_uint32), ("dropped", C.c_uint32),
                ("interface_dropped", C.c_uint32), ("captured", C.c_uint32),
                ("sent", C.c_uint32), ("network_dropped", C.c_uint32)]


def _text(value: bytes | None) -> str:
    return (value or b"").decode("utf-8", errors="replace")


def _failure(message: str, default: str = "capture_error") -> CaptureError:
    lower = message.lower()
    code = "capture_permission" if any(w in lower for w in (
        "access is denied", "permission", "administrator", "access denied"
    )) else default
    return CaptureError(message or "Npcap returned an unspecified error", code)


class Npcap:
    """Loads the installed system DLL explicitly, never a DLL from the cwd."""

    def __init__(self):
        self._closed = False
        if os.name != "nt":
            raise CaptureError("Npcap requires Windows", "npcap_unavailable")
        kernel = C.WinDLL("kernel32", use_last_error=True)
        kernel.GetSystemDirectoryW.argtypes = [C.c_wchar_p, C.c_uint32]
        kernel.GetSystemDirectoryW.restype = C.c_uint32
        directory = C.create_unicode_buffer(32768)
        size = kernel.GetSystemDirectoryW(directory, len(directory))
        if not 0 < size < len(directory):
            raise CaptureError("Cannot locate the Windows system directory", "npcap_unavailable")
        dll_dir = Path(directory.value) / "Npcap"
        try:
            # Keep the directory cookie alive for dependent Packet.dll loading.
            self._dll_directory = os.add_dll_directory(str(dll_dir))
            self._dll = C.CDLL(str(dll_dir / "wpcap.dll"), winmode=0x100 | 0x800)
        except OSError as exc:
            if hasattr(self, "_dll_directory"):
                self._dll_directory.close()
            raise CaptureError("Installed Npcap DLL is unavailable", "npcap_unavailable") from exc
        self._bind()
        error = C.create_string_buffer(256)
        if self._dll.pcap_init(1, error) != 0:  # PCAP_CHAR_ENC_UTF_8
            raise _failure(_text(error.value), "npcap_unavailable")

    def close(self):
        """Release the DLL-search registration, without closing owned captures.

        A Capture retains this owner/DLL until its own close. No new handles may
        be opened after owner.close(); the loaded DLL remains usable by handles.
        """
        cookie = getattr(self, "_dll_directory", None)
        if cookie is not None:
            cookie.close()
            self._dll_directory = None
        self._closed = True

    def __del__(self):
        # No foreign function is called from finalization.
        self.close()

    def _require_open(self):
        if self._closed:
            raise CaptureError("Npcap owner is closed", "npcap_unavailable")

    def _bind(self):
        signatures = {
            "pcap_init": ([C.c_uint, C.c_char_p], C.c_int),
            "pcap_findalldevs": ([C.POINTER(C.POINTER(_Interface)), C.c_char_p], C.c_int),
            "pcap_freealldevs": ([C.POINTER(_Interface)], None),
            "pcap_open_live": ([C.c_char_p, C.c_int, C.c_int, C.c_int, C.c_char_p], C.c_void_p),
            "pcap_open_offline": ([C.c_char_p, C.c_char_p], C.c_void_p),
            "pcap_datalink": ([C.c_void_p], C.c_int),
            "pcap_setnonblock": ([C.c_void_p, C.c_int, C.c_char_p], C.c_int),
            "pcap_compile": ([C.c_void_p, C.POINTER(_Bpf), C.c_char_p, C.c_int, C.c_uint32], C.c_int),
            "pcap_setfilter": ([C.c_void_p, C.POINTER(_Bpf)], C.c_int),
            "pcap_freecode": ([C.POINTER(_Bpf)], None),
            "pcap_next_ex": ([C.c_void_p, C.POINTER(C.POINTER(_Header)),
                              C.POINTER(C.POINTER(C.c_ubyte))], C.c_int),
            "pcap_geterr": ([C.c_void_p], C.c_char_p),
            "pcap_stats": ([C.c_void_p, C.POINTER(_Stats)], C.c_int),
            "pcap_close": ([C.c_void_p], None),
        }
        try:
            for name, (args, result) in signatures.items():
                function = getattr(self._dll, name)
                function.argtypes, function.restype = args, result
        except AttributeError as exc:
            raise CaptureError("Installed Npcap API is incomplete", "npcap_unavailable") from exc

    def interfaces(self) -> list[dict[str, str]]:
        self._require_open()
        first = C.POINTER(_Interface)()
        error = C.create_string_buffer(256)
        if self._dll.pcap_findalldevs(C.byref(first), error) != 0:
            raise _failure(_text(error.value))
        result = []
        try:
            current = first
            while current:
                if len(result) >= 256:
                    raise CaptureError("Interface enumeration exceeded its bound", "capacity_exceeded")
                entry = current.contents
                identifier = _text(entry.name)
                result.append({"id": identifier, "name": _text(entry.description) or identifier})
                current = entry.next
        finally:
            self._dll.pcap_freealldevs(first)
        return result

    def open_live(self, device: str) -> "Capture":
        self._require_open()
        if not device or "\0" in device:
            raise CaptureError("Invalid network interface", "device_unavailable")
        error = C.create_string_buffer(256)
        handle = self._dll.pcap_open_live(device.encode("utf-8"), 262144, 0, 100, error)
        if not handle:
            raise _failure(_text(error.value), "device_unavailable")
        try:
            if self._dll.pcap_setnonblock(handle, 1, error) != 0:
                raise _failure(_text(error.value))
            program = _Bpf()
            if self._dll.pcap_compile(handle, C.byref(program), b"tcp port 13328", 1, 0xFFFFFFFF) != 0:
                raise _failure(_text(self._dll.pcap_geterr(handle)))
            try:
                if self._dll.pcap_setfilter(handle, C.byref(program)) != 0:
                    raise _failure(_text(self._dll.pcap_geterr(handle)))
            finally:
                self._dll.pcap_freecode(C.byref(program))
            return Capture(self, handle, offline=False, warning=_text(error.value))
        except BaseException:
            self._dll.pcap_close(handle)
            raise

    def open_offline(self, path: str | os.PathLike) -> "Capture":
        self._require_open()
        error = C.create_string_buffer(256)
        handle = self._dll.pcap_open_offline(os.fsencode(Path(path).resolve()), error)
        if not handle:
            raise _failure(_text(error.value))
        try:
            return Capture(self, handle, offline=True)
        except BaseException:
            self._dll.pcap_close(handle)
            raise


class Capture:
    def __init__(self, owner: Npcap, handle, *, offline: bool, warning: str = ""):
        self._owner, self._handle = owner, handle
        self.offline, self.warning = offline, warning
        self.linktype = owner._dll.pcap_datalink(handle)
        if self.linktype < 0:
            raise _failure(_text(owner._dll.pcap_geterr(handle)))

    def next_packet(self) -> tuple[float, bytes] | None:
        if not self._handle:
            raise CaptureError("Capture is closed")
        header, data = C.POINTER(_Header)(), C.POINTER(C.c_ubyte)()
        status = self._owner._dll.pcap_next_ex(self._handle, C.byref(header), C.byref(data))
        if status == 0:
            return None
        if status == -2 and self.offline:
            raise StopIteration
        if status != 1:
            raise _failure(_text(self._owner._dll.pcap_geterr(self._handle)))
        item = header.contents
        if item.caplen > 262144 or item.caplen < item.length or not 0 <= item.ts.tv_usec < 1_000_000:
            raise CaptureError("Truncated or invalid capture packet")
        # Npcap owns these pointers; copy before another call can invalidate them.
        return item.ts.tv_sec + item.ts.tv_usec / 1_000_000, C.string_at(data, item.caplen)

    @staticmethod
    def wait(stop_event: threading.Event, timeout: float = 0.05) -> bool:
        """Return true if cancellation was requested; never spin when idle."""
        return stop_event.wait(min(0.25, max(0.001, timeout)))

    def stats(self) -> dict:
        if self.offline or not self._handle:
            return {"received": None, "dropped": None, "interface_dropped": None}
        counters = _Stats()
        if self._owner._dll.pcap_stats(self._handle, C.byref(counters)) != 0:
            raise _failure(_text(self._owner._dll.pcap_geterr(self._handle)))
        return {key: getattr(counters, key) for key in ("received", "dropped", "interface_dropped")}

    def close(self):
        if self._handle:
            self._owner._dll.pcap_close(self._handle)
            self._handle = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
