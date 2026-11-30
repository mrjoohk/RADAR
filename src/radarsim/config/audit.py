"""UF-01-07 audit_config_usage: static analysis of config key definitions vs reads (REQ-025)."""
from __future__ import annotations

import ast
from pathlib import Path

from .schema import DEFAULT_SCHEMA, ConfigSchema

READ_CALLS = {"get", "require_key"}


def _normalized_names(schema: ConfigSchema) -> dict:
    """Map normalised key name -> schema key (``*_deg`` keys are read as ``*_rad``)."""
    out = {}
    for k, spec in schema.keys.items():
        out[k[:-4] + "_rad" if spec.unit == "deg" else k] = k
    return out


def audit_config_usage(schema: ConfigSchema = DEFAULT_SCHEMA, source_tree: Path | str = ".") -> dict:
    """Return config_usage report {keys: {key: {defined_at, read_at, unit}}, summary, ...}."""
    root = Path(source_tree)
    names = _normalized_names(schema)
    reads: dict[str, list[str]] = {k: [] for k in schema.keys}
    dynamic: list[str] = []
    parse_errors: list[str] = []
    files = sorted(root.rglob("*.py")) if root.exists() else []
    for f in files:
        try:
            tree = ast.parse(f.read_text(encoding="utf-8"), filename=str(f))
        except (SyntaxError, UnicodeDecodeError) as exc:
            parse_errors.append(f"{f}: {exc}")
            continue
        rel = f.relative_to(root).as_posix()
        for node in ast.walk(tree):
            key_node = None
            if isinstance(node, ast.Subscript):
                key_node = node.slice
            elif isinstance(node, ast.Call) and isinstance(node.func, (ast.Attribute, ast.Name)):
                fname = node.func.attr if isinstance(node.func, ast.Attribute) else node.func.id
                if fname in READ_CALLS and node.args:
                    key_node = node.args[0]
            if key_node is None:
                continue
            if isinstance(key_node, ast.Constant) and isinstance(key_node.value, str):
                skey = names.get(key_node.value)
                if skey is not None:
                    reads[skey].append(f"{rel}:{node.lineno}")
            elif isinstance(key_node, ast.JoinedStr):
                dynamic.append(f"{rel}:{node.lineno}")
    keys = {}
    for k, spec in schema.keys.items():
        keys[k] = {"defined_at": "radarsim/config/schema.py", "read_at": reads[k],
                   "unit": spec.unit or None, "consumers": list(spec.consumers)}
    dead = [k for k in schema.keys if not reads[k]]
    unitless = [k for k, s in schema.keys.items() if s.truth and not s.unit]
    return {"keys": keys, "dead_keys_list": dead, "unitless_truth_keys_list": unitless,
            "dynamic_access": dynamic, "parse_errors": parse_errors,
            "summary": {"dead_keys": len(dead), "unitless_truth_keys": len(unitless),
                        "dynamic_access": len(dynamic), "parse_errors": len(parse_errors)}}
