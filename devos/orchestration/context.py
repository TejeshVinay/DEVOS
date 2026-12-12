"""Bounded, read-only repository reconnaissance; never runs project code."""
import os
from pathlib import Path
from ..meeting import _model_excerpt, _sensitive_path


def inspect_project(source):
    root=Path(source).resolve(strict=True); files=[]; excerpts={}; remaining=24000
    excluded={'.git','.devos','.venv','node_modules','dist','build','__pycache__'}
    for directory,dirs,names in os.walk(root,followlinks=False):
        here=Path(directory)
        dirs[:]=[d for d in sorted(dirs) if d not in excluded and not d.startswith('.')
                  and not (here/d).is_symlink() and (here/d).resolve().is_relative_to(root)]
        if len(here.relative_to(root).parts)>=4: dirs[:]=[]
        for name in sorted(names):
            path=here/name
            if name.startswith('.') or _sensitive_path(path) or path.is_symlink() or not path.resolve().is_relative_to(root): continue
            relative=path.relative_to(root).as_posix(); files.append(relative)
            if remaining and path.suffix.lower() in {'.md','.json','.toml'} and path.stat().st_size<=6000:
                text=path.read_text(encoding='utf-8',errors='replace')
                text=_model_excerpt(text,remaining); excerpts[relative]=text; remaining-=len(text.encode())
            if len(files)>=200: return dict(files=files,excerpts=excerpts,coverage='bounded: first 200 files, depth 4')
    return dict(files=files,excerpts=excerpts,coverage='bounded: depth 4, selected text excerpts only')
