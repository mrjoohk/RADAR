"""UF-09-03 traced / trace_context."""
import pytest

from radarsim.errors import RadarSimError
from radarsim.trace import current_trace, trace_context, traced


@traced("test.alpha", assumptions=("alpha_model: linear",), flags=lambda r, *a, **k: {"alpha_result": r})
def alpha(x):
    return 2 * x


@traced("test.fails")
def fails():
    raise ValueError("boom")


def test_traced_records_module_and_flags():
    assert alpha(1) == 2 and current_trace() is None  # outside a context: not traced
    with trace_context() as tr:
        alpha(2)
        alpha(3)
        with pytest.raises(ValueError):
            fails()
    assert tr.module_ids == ["test.alpha", "test.fails"]
    assert tr.call_counts == {"test.alpha": 2, "test.fails": 1}
    assert tr.flags["alpha_result"] == 6 and tr.status == {"test.alpha": "ok", "test.fails": "error"}
    assert tr.declared_assumptions["test.alpha"] == ("alpha_model: linear",)
    assert current_trace() is None


def test_nested_context_rejected():
    with trace_context():
        with pytest.raises(RadarSimError) as ei:
            with trace_context():
                pass
        assert ei.value.code == "nested_trace"
