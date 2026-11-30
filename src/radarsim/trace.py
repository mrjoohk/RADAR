"""UF-09-03 record_call_trace: execution trace of public UF calls.

``@traced(module_id, assumptions=..., flags=...)`` appends the module id to the trace of
the active :func:`trace_context`. Calls outside a context are not traced (library use).
"""
from __future__ import annotations

import contextlib
import contextvars
import functools
from dataclasses import dataclass, field
from typing import Any, Callable, Iterator

from .errors import RadarSimError


@dataclass
class ExecutionTrace:
    module_ids: list = field(default_factory=list)
    flags: dict = field(default_factory=dict)
    declared_assumptions: dict = field(default_factory=dict)
    call_counts: dict = field(default_factory=dict)
    status: dict = field(default_factory=dict)

    def record(self, module_id: str, assumptions: tuple) -> None:
        if module_id not in self.call_counts:
            self.module_ids.append(module_id)
            self.call_counts[module_id] = 0
            self.status[module_id] = "ok"
        self.call_counts[module_id] += 1
        if assumptions:
            self.declared_assumptions[module_id] = tuple(assumptions)

    def add_assumptions(self, module_id: str, assumptions: tuple) -> None:
        self.declared_assumptions[module_id] = tuple(assumptions)


_ACTIVE: contextvars.ContextVar[ExecutionTrace | None] = contextvars.ContextVar("radarsim_trace", default=None)


@contextlib.contextmanager
def trace_context() -> Iterator[ExecutionTrace]:
    if _ACTIVE.get() is not None:
        raise RadarSimError("nested_trace", None, "trace_context is already active")
    tr = ExecutionTrace()
    token = _ACTIVE.set(tr)
    try:
        yield tr
    finally:
        _ACTIVE.reset(token)


def current_trace() -> ExecutionTrace | None:
    return _ACTIVE.get()


def set_flag(name: str, value: Any) -> None:
    tr = _ACTIVE.get()
    if tr is not None:
        tr.flags[name] = value


def traced(module_id: str, assumptions: tuple = (),
           flags: Callable[..., dict] | None = None) -> Callable:
    def deco(fn: Callable) -> Callable:
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            tr = _ACTIVE.get()
            if tr is None:
                return fn(*args, **kwargs)
            tr.record(module_id, assumptions)
            try:
                result = fn(*args, **kwargs)
            except Exception:
                tr.status[module_id] = "error"
                raise
            if flags is not None:
                tr.flags.update(flags(result, *args, **kwargs) or {})
            return result
        wrapper.__radarsim_module_id__ = module_id
        return wrapper
    return deco
