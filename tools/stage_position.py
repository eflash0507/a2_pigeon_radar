"""Add pinned Windows wheels and the matching Tcl/Tk runtime to an empty stage."""
from pathlib import Path, PurePosixPath
import hashlib
import json
import shutil
import sys
import zipfile


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def install(cache, runtime, lock):
    package = lock['position']
    if digest(cache/package['tcltk']['fileName']) != package['tcltk']['sha256']:
        raise RuntimeError('Invalid Tcl/Tk MSI')
    tk = cache/'tcltk'
    for name in ['_tkinter.pyd', 'tk86t.dll', 'tcl86t.dll', 'zlib1.dll']:
        shutil.copyfile(tk/'DLLs'/name, runtime/name)
    shutil.copytree(tk/'Lib/tkinter', runtime/'tkinter', ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    for name in ['tcl8','tcl8.6','tk8.6']:
        shutil.copytree(tk/'tcl'/name, runtime/'tcl'/name)
    artifacts = {p.relative_to(runtime).as_posix():digest(p)
                 for p in runtime.rglob('*') if p.is_file() and
                 (p.suffix == '.pyd' and p.name == '_tkinter.pyd' or
                  p.name in ('tcl86t.dll','tk86t.dll','zlib1.dll') or
                  p.relative_to(runtime).parts[0] in ('tkinter','tcl'))}
    tree_hash=hashlib.sha256(json.dumps(artifacts,sort_keys=True).encode()).hexdigest()
    if package['tcltk'].get('treeSha256') != tree_hash:
        raise RuntimeError('Unexpected Tcl/Tk files: '+tree_hash)
    for wheel, expected in package['wheels'].items():
        if digest(cache/wheel) != expected:
            raise RuntimeError('Wheel checksum failed: '+wheel)
        with zipfile.ZipFile(cache/wheel) as z:
            if len(z.infolist()) > 6000 or sum(i.file_size for i in z.infolist()) > 256*1024**2:
                raise RuntimeError('Unexpected wheel size')
            for info in z.infolist():
                name = PurePosixPath(info.filename)
                if info.is_dir():
                    continue
                if (name.is_absolute() or '..' in name.parts or ':' in info.filename or
                        '\\' in info.filename or info.external_attr >> 28 == 10):
                    raise RuntimeError('Unexpected wheel member')
                if name.parts[0].endswith('.data'):
                    if name.parts[1] not in ('purelib','platlib'):
                        raise RuntimeError('Unsupported wheel scheme')
                    name = PurePosixPath(*name.parts[2:])
                if 'tests' in name.parts and name.as_posix() not in (
                        'numpy/_core/tests/__init__.py','numpy/_core/tests/_natype.py'):
                    continue
                if '__pycache__' in name.parts or name.suffix in ('.pyc','.pyo'):
                    continue
                path = runtime / name
                if not path.resolve().is_relative_to(runtime):
                    raise RuntimeError('Unexpected wheel target')
                path.parent.mkdir(parents=True,exist_ok=True)
                with z.open(info) as inp, path.open('xb') as dest:
                    shutil.copyfileobj(inp,dest)


if __name__ == '__main__':
    cache, runtime, lock = (Path(arg).resolve() for arg in sys.argv[1:])
    install(cache, runtime, json.loads(lock.read_text(encoding='utf-8-sig')))
