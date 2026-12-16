"""Read-only imports of the project's existing, reviewed components."""
from functools import lru_cache
import importlib
import importlib.util
from pathlib import Path
import sys
from types import SimpleNamespace

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT
RESEARCH = Path(__file__).resolve().parent


def _file(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@lru_cache(maxsize=1)
def load():
    # This is a separate process, not an injection into the running radar.
    if str(BACKEND) not in sys.path:
        sys.path.insert(0, str(BACKEND))
    modules = {}
    for name in ('player_protocol', 'player_roster', 'own_character', 'packet_stream', 'npcap_capture'):
        module = importlib.import_module(name)
        if Path(module.__file__).resolve() != (BACKEND/(name+'.py')).resolve():
            raise RuntimeError('Conflicting module path: '+name)
        modules[name] = module
    modules['player_protocol'].verify_vendor()
    tracker = _file('_contact_distance_observations', RESEARCH/'tracker.py')
    sources = _file('_contact_distance_sources', RESEARCH/'position_sources.py')
    dependencies = sources.dependency_hashes()
    if any(row.get('currentAppMatchesSnapshot') is False for row in dependencies):
        raise RuntimeError('The position-reader snapshot differs from the current backend')
    return SimpleNamespace(
        Roster=modules['player_roster'].Roster,
        Tracker=tracker.PositionTracker,
        decode=modules['player_protocol'].decode_player_record,
        ProtocolError=modules['player_protocol'].ProtocolError,
        extract=sources.extract_position,
        OWN_REVIEWED=modules['own_character'].REVIEWED,
        PacketPipeline=modules['packet_stream'].PacketPipeline,
        RecordError=modules['packet_stream'].RecordError,
        Npcap=modules['npcap_capture'].Npcap,
        CaptureError=modules['npcap_capture'].CaptureError,
        dependency_hashes=sources.dependency_hashes,
    )
