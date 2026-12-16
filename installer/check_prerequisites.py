"""Bounded installed-runtime/Npcap probe. Never opens a capture handle.

Exit codes: 0 = enumeration ready, 10 = Npcap unavailable/unusable,
11 = access refused, 12 = private runtime/backend invalid.
Only fixed status codes and an interface count leave the process.
"""
from __future__ import annotations

import argparse
import contextlib
import importlib
import io
import json
import os
from pathlib import Path
import struct
import subprocess
import sys

PROBE_TIMEOUT_SECONDS = 15
MAX_JSON_BYTES = 1024
EXIT_CODES = {0, 10, 11, 12}


def result(exit_code: int, code: str, interface_count: int | None = None) -> dict:
    return {
        "schemaVersion": 1,
        "status": "ready" if exit_code == 0 else "not_ready",
        "code": code,
        "exitCode": exit_code,
        "interfaceCount": interface_count,
        "captureTested": False,
    }


def check_runtime(app_dir: Path) -> None:
    if os.name != "nt" or sys.version_info < (3, 10) or struct.calcsize("P") != 8:
        raise RuntimeError("unsupported runtime")
    expected = (app_dir / "runtime" / "python" / "python.exe").resolve()
    if Path(sys.executable).resolve() != expected:
        raise RuntimeError("private runtime required")
    backend = app_dir / "backend"
    for filename in ("npcap_capture.py", "packet_stream.py", "player_protocol.py",
                     "player_roster.py", "radar_service.py"):
        if not (backend / filename).is_file():
            raise RuntimeError("incomplete backend")
    for filename in ("asmo_appearance.wav", "ely_appearance.wav"):
        if not (backend / "sounds" / filename).is_file():
            raise RuntimeError("missing sound")
    # Explicit, local imports also work with the isolated embeddable _pth file.
    sys.path.insert(0, str(backend))
    for name in ("ctypes", "winsound", "threading", "hashlib"):
        importlib.import_module(name)
    protocol = importlib.import_module("player_protocol")
    protocol.verify_vendor()
    importlib.import_module("radar_service")  # Does not construct a service/worker.
    # Check the shipped XY, 3D, history and UI imports before offering launch.
    from prototypes.contact_distance_delta_002 import bindings, installed_window
    from prototypes.contact_distance_delta_002 import visual_xy, shared_service, app
    importlib.import_module("pvp_effects")
    bindings.load()
    importlib.import_module("_contact_distance_sources")._readers()
    for module in (visual_xy, shared_service, app, installed_window):
        if not Path(module.__file__).resolve().is_relative_to(backend):
            raise RuntimeError("position component outside bundle")
    tk = installed_window.private_tk()
    interp = tk.Tcl()
    if not Path(interp.eval("info library")).resolve().is_relative_to(expected.parent):
        raise RuntimeError("external Tcl library")
    if not (expected.parent / "tcl/tk8.6/tk.tcl").is_file():
        raise RuntimeError("missing private Tk library")


def probe(app_dir: Path, *, runtime_check=check_runtime, adapter_loader=None) -> dict:
    try:
        runtime_check(app_dir)
        adapter = (adapter_loader or (lambda: importlib.import_module("npcap_capture")))()
    except Exception:
        return result(12, "runtime_backend_invalid")
    capture = None
    try:
        capture = adapter.Npcap()
        interfaces = capture.interfaces()
        if not isinstance(interfaces, list) or len(interfaces) > 256:
            return result(10, "npcap_unusable")
        if not interfaces:
            return result(10, "no_interfaces", 0)
        return result(0, "enumeration_ready", len(interfaces))
    except Exception as exc:
        if getattr(exc, "code", None) == "capture_permission" or getattr(exc, "winerror", None) == 5:
            return result(11, "capture_permission")
        return result(10, "npcap_unavailable")
    finally:
        if capture is not None:
            try:
                capture.close()
            except Exception:
                pass


def bounded_probe(app_dir: Path, *, runner=subprocess.run) -> dict:
    command = [sys.executable, "-I", "-B", "-X", "utf8", str(Path(__file__).resolve()),
               "--worker", "--app-dir", str(app_dir)]
    try:
        completed = runner(
            command, cwd=app_dir, stdin=subprocess.DEVNULL, capture_output=True,
            timeout=PROBE_TIMEOUT_SECONDS,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        if completed.returncode not in EXIT_CODES or len(completed.stdout) > MAX_JSON_BYTES:
            return result(12, "probe_failed")
        value = json.loads(completed.stdout.decode("utf-8"))
        count = value.get("interfaceCount")
        if (
            set(value) != {"schemaVersion", "status", "code", "exitCode", "interfaceCount", "captureTested"}
            or value.get("schemaVersion") != 1
            or value.get("exitCode") != completed.returncode
            or value.get("captureTested") is not False
            or value.get("status") != ("ready" if completed.returncode == 0 else "not_ready")
            or value.get("code") not in {
                "enumeration_ready", "runtime_backend_invalid", "npcap_unusable",
                "no_interfaces", "capture_permission", "npcap_unavailable",
            }
            or (count is not None and (type(count) is not int or not 0 <= count <= 256))
            or (completed.returncode == 0 and (count is None or count == 0))
        ):
            return result(12, "probe_failed")
        return value
    except subprocess.TimeoutExpired:
        # subprocess.run kills and waits for this single worker on timeout.
        return result(10, "probe_timeout")
    except Exception:
        return result(12, "probe_failed")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-dir", type=Path, default=Path(__file__).resolve().parent.parent)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    app_dir = args.app_dir.resolve()
    # Never leak backend exception text, adapter names or interface identifiers.
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        value = probe(app_dir) if args.worker else bounded_probe(app_dir)
    encoded = json.dumps(value, ensure_ascii=True, separators=(",", ":")) + "\n"
    if args.output is not None:
        try:
            args.output.write_text(encoded, encoding="utf-8")
        except OSError:
            value = result(12, "report_write_failed")
            encoded = json.dumps(value, separators=(",", ":")) + "\n"
    sys.stdout.write(encoded)
    return value["exitCode"]


if __name__ == "__main__":
    raise SystemExit(main())
