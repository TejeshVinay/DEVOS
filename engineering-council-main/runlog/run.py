"""The per-run log file and the call tracer. See runlog/__init__.py."""

from __future__ import annotations

import asyncio
import contextvars
import enum
import functools
import importlib
import inspect
import logging
import os
import pkgutil
import re
import sys
import threading
import time
import types
from pathlib import Path
from typing import Any, Callable, Optional

PACKAGES = ("harness", "meetings", "team", "memory", "council", "council_a2a", "gateway", "standup", "llm")
SKIP_FUNCTIONS = {"_emit", "llm_event", "step_chunk", "_describe"}  # called once per streamed word: the model replies are logged whole under llm.io, so tracing each chunk only floods the log
SKIP_MODULES = ("tui", "runlog")  # a module whose path contains one of these is not traced (screen drawing, and the logger itself)
NOISY = ("httpx", "httpcore", "grpc", "google", "urllib3", "asyncio", "watchfiles", "multipart", "hpack", "h2")
SECRET = re.compile(r"(AIza[0-9A-Za-z_\-]{30,}|sk-[A-Za-z0-9_\-]{20,}|ghp_[A-Za-z0-9]{20,})")
ARG_LIMIT, RESULT_LIMIT = 300, 300
HOT_AFTER, HOT_EVERY = 40, 500  # a function called more than HOT_AFTER times is on a per-token path: after that only every HOT_EVERY-th call is logged
_calls: dict[str, int] = {}

_lock = threading.Lock()
_state: dict[str, Any] = {"dir": None, "path": None, "handler": None, "traced": False}
_depth: contextvars.ContextVar[int] = contextvars.ContextVar("runlog_depth", default=0)
log = logging.getLogger("trace")


class _Redact(logging.Filter):
    """Keys and tokens never reach the file, whatever a caller logs."""

    def __init__(self) -> None:
        super().__init__()
        self.literals = [v for k, v in os.environ.items() if v and len(v) >= 12 and any(w in k.upper() for w in ("KEY", "TOKEN", "SECRET", "PASSWORD"))]

    def filter(self, record: logging.LogRecord) -> bool:
        text = record.getMessage()
        for lit in self.literals:
            text = text.replace(lit, "[redacted]")
        record.msg, record.args = SECRET.sub("[redacted]", text), None
        return True


def current_path() -> Optional[Path]:
    return _state["path"]


def _off() -> bool:
    setting = os.environ.get("COUNCIL_RUNLOG", "").lower()
    return setting == "off" or (setting != "on" and "PYTEST_CURRENT_TEST" in os.environ)  # `on` forces it, which is how this module is tested


def start(project_dir: Path, label: str = "run", trace: bool = True) -> Optional[Path]:
    """Opens `<project_dir>/logs/<label>-<timestamp>.log` and routes every log record to it. Returns the path, or None when logging is switched off
    (COUNCIL_RUNLOG=off, or running under pytest)."""
    if _off():
        return None
    with _lock:
        stop()
        folder = Path(project_dir) / "logs"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{label}-{time.strftime('%Y%m%d-%H%M%S')}.log"
        handler = logging.FileHandler(path, encoding="utf-8")
        handler.setLevel(logging.DEBUG)
        handler.setFormatter(logging.Formatter("%(asctime)s.%(msecs)03d %(levelname)-7s [%(threadName)s] %(name)s: %(message)s", "%Y-%m-%d %H:%M:%S"))
        handler.addFilter(_Redact())
        root = logging.getLogger()
        before = root.level or logging.WARNING
        for existing in root.handlers:  # a console must not start printing everything the file now records
            if existing.level == logging.NOTSET:
                existing.setLevel(before)
        root.addHandler(handler)
        root.setLevel(logging.DEBUG)
        for name in NOISY:
            logging.getLogger(name).setLevel(logging.INFO)
        _state.update(dir=Path(project_dir), path=path, handler=handler)
        _hook_exceptions()
        log.info("run log opened: %s (python %s, pid %s, cwd %s)", path, sys.version.split()[0], os.getpid(), os.getcwd())
        log.info("argv: %s", sys.argv)
        if trace:
            _install_tracing()
        return path


def ensure(project_dir: Path, label: str = "run") -> Optional[Path]:
    """Keeps the log that is already open for this project; opens a new one otherwise (a resumed run is a new run)."""
    if _off():
        return None
    if _state["handler"] is not None and _state["dir"] is not None and Path(_state["dir"]).resolve() == Path(project_dir).resolve():
        return _state["path"]
    return start(project_dir, label)


def stop() -> None:
    handler = _state["handler"]
    if handler is not None:
        log.info("run log closed")
        logging.getLogger().removeHandler(handler)
        handler.close()
    _state.update(dir=None, path=None, handler=None)


def _hook_exceptions() -> None:
    if getattr(sys.excepthook, "_runlog", False):
        return
    previous = sys.excepthook

    def hook(kind: type, value: BaseException, tb: Optional[types.TracebackType]) -> None:
        logging.getLogger("uncaught").critical("uncaught %s: %s", kind.__name__, value, exc_info=(kind, value, tb))
        previous(kind, value, tb)

    hook._runlog = True  # type: ignore[attr-defined]
    sys.excepthook = hook
    threading.excepthook = lambda a: logging.getLogger("uncaught").critical("uncaught in thread %s: %s", getattr(a.thread, "name", "?"), a.exc_value, exc_info=(a.exc_type, a.exc_value, a.exc_traceback))


# --------------------------------------------------------------------------- the call tracer


def _short(value: Any, limit: int) -> str:
    try:
        text = repr(value)
    except Exception:  # noqa: BLE001 - a repr that fails must not break the traced call
        text = f"<{type(value).__name__}: repr failed>"
    text = " ".join(text.split())
    return text if len(text) <= limit else f"{text[:limit]}...(+{len(text) - limit} chars)"


def _args(args: tuple, kwargs: dict) -> str:
    return ", ".join([_short(a, ARG_LIMIT) for a in args] + [f"{k}={_short(v, ARG_LIMIT)}" for k, v in kwargs.items()])


def _wrap(fn: Callable[..., Any], qual: str) -> Callable[..., Any]:
    if getattr(fn, "_runlog_wrapped", False):
        return fn
    if inspect.isasyncgenfunction(fn) or inspect.isgeneratorfunction(fn):
        @functools.wraps(fn)
        def gen(*args: Any, **kwargs: Any) -> Any:
            log.debug("%s> %s(%s) [generator]", "  " * _depth.get(), qual, _args(args, kwargs))
            return fn(*args, **kwargs)
        gen._runlog_wrapped = True  # type: ignore[attr-defined]
        return gen

    def enter(args: tuple, kwargs: dict) -> tuple[float, contextvars.Token, bool]:
        depth = _depth.get()
        n = _calls[qual] = _calls.get(qual, 0) + 1
        shown = n <= HOT_AFTER or n % HOT_EVERY == 0
        if n == HOT_AFTER + 1:
            log.debug("%s[trace] %s has been called %d times: it is on a per-token path, so from now on only every %dth call is logged (the model text itself is under llm.io)", "  " * depth, qual, HOT_AFTER, HOT_EVERY)
        if shown:
            log.debug("%s> %s(%s)%s", "  " * depth, qual, _args(args, kwargs), f"  [call #{n}]" if n > HOT_AFTER else "")
        return time.perf_counter(), _depth.set(depth + 1), shown

    def leave(started: float, token: contextvars.Token, shown: bool, result: Any = None, error: Optional[BaseException] = None) -> None:
        try:
            _depth.reset(token)
        except ValueError:  # reset in another context (a coroutine resumed elsewhere): the depth is only cosmetic
            pass
        ms = (time.perf_counter() - started) * 1000
        indent = "  " * _depth.get()
        if error is None:
            if shown:
                log.debug("%s< %s -> %s (%.1f ms)", indent, qual, _short(result, RESULT_LIMIT), ms)
        elif isinstance(error, (asyncio.CancelledError, GeneratorExit, StopIteration)):
            if shown:
                log.debug("%s< %s ended by %s (%.1f ms)", indent, qual, type(error).__name__, ms)
        else:
            log.warning("%s! %s raised %s: %s (%.1f ms)", indent, qual, type(error).__name__, _short(str(error), 500).strip("'\""), ms)

    if inspect.iscoroutinefunction(fn):
        @functools.wraps(fn)
        async def awrapper(*args: Any, **kwargs: Any) -> Any:
            started, token, shown = enter(args, kwargs)
            try:
                result = await fn(*args, **kwargs)
            except BaseException as exc:
                leave(started, token, shown, error=exc)
                raise
            leave(started, token, shown, result)
            return result
        awrapper._runlog_wrapped = True  # type: ignore[attr-defined]
        return awrapper

    @functools.wraps(fn)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        started, token, shown = enter(args, kwargs)
        try:
            result = fn(*args, **kwargs)
        except BaseException as exc:
            leave(started, token, shown, error=exc)
            raise
        leave(started, token, shown, result)
        return result
    wrapper._runlog_wrapped = True  # type: ignore[attr-defined]
    return wrapper


def _traceable_class(cls: type) -> bool:
    """Models and enums are data; their generated methods are not worth a line each."""
    return not (issubclass(cls, enum.Enum) or getattr(cls, "_is_protocol", False) or hasattr(cls, "model_fields") or hasattr(cls, "__pydantic_fields__"))


def _modules() -> list[types.ModuleType]:
    found: list[types.ModuleType] = []
    for name in PACKAGES:
        try:
            pkg = importlib.import_module(name)
        except Exception:  # noqa: BLE001 - a package that is not installed is simply not traced
            continue
        found.append(pkg)
        for info in pkgutil.walk_packages(getattr(pkg, "__path__", []), prefix=name + "."):
            if any(s in info.name for s in SKIP_MODULES) or info.name.endswith("__main__"):
                continue
            try:
                found.append(importlib.import_module(info.name))
            except Exception as exc:  # noqa: BLE001
                log.debug("not traced (import failed): %s: %s", info.name, exc)
    return found


def _install_tracing() -> None:
    if _state["traced"]:
        return
    _state["traced"] = True
    swaps: dict[int, Callable[..., Any]] = {}
    modules = _modules()
    count = 0
    for mod in modules:
        for attr, value in list(vars(mod).items()):
            if isinstance(value, types.FunctionType) and value.__module__ == mod.__name__ and not attr.startswith("__") and attr not in SKIP_FUNCTIONS:
                wrapped = _wrap(value, f"{mod.__name__}.{attr}")
                if wrapped is not value:
                    swaps[id(value)] = wrapped
                    setattr(mod, attr, wrapped)
                    count += 1
            elif isinstance(value, type) and value.__module__ == mod.__name__ and _traceable_class(value):
                for name, member in list(vars(value).items()):
                    if name.startswith("__") or name in SKIP_FUNCTIONS:
                        continue
                    try:
                        if isinstance(member, types.FunctionType):
                            setattr(value, name, _wrap(member, f"{mod.__name__}.{value.__name__}.{name}"))
                            count += 1
                        elif isinstance(member, (staticmethod, classmethod)) and isinstance(member.__func__, types.FunctionType):
                            setattr(value, name, type(member)(_wrap(member.__func__, f"{mod.__name__}.{value.__name__}.{name}")))
                            count += 1
                    except (TypeError, AttributeError):  # a slotted or frozen class that refuses; skip it
                        continue
    for mod in modules:  # `from x import f` made copies: point them at the traced function too
        for attr, value in list(vars(mod).items()):
            if isinstance(value, types.FunctionType) and id(value) in swaps and getattr(mod, attr) is value:
                setattr(mod, attr, swaps[id(value)])
    log.info("call tracing on: %d functions in %d modules (%s)", count, len(modules), ", ".join(PACKAGES))
