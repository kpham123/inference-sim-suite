"""Loads targets/<company>.yaml over targets/_shared.yaml. Company numbers live there, never in model code.
Refuses a number without a source. Records which fields have no public figure."""
import os

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCES = ("https://", "assumed:", "scenario")


def _merge(a, b):
    out = dict(a)
    for k, v in b.items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) and "value" not in v else v
    return out


def _flatten(node, path, assumed):
    """Replace every {value, source} with its value."""
    if isinstance(node, dict):
        if "value" in node and "source" in node:
            src = str(node["source"])
            if not src.startswith(SOURCES):
                raise ValueError(f"{path}: no source")
            if src.startswith("assumed:"):
                assumed[path] = src
            return node["value"]
        if "value" in node and "check" not in node:
            raise ValueError(f"{path}: no source")
        return {k: _flatten(v, f"{path}.{k}" if path else k, assumed) for k, v in node.items()}
    return node


class Target(dict):
    assumed = None     # {field: why} for every input that has no public figure


def load(name):
    return build(_merge(read("_shared"), read(name)))


def read(name):
    with open(os.path.join(HERE, "targets", name + ".yaml"), encoding="utf-8") as f:
        return yaml.safe_load(f)


def build(raw):
    assumed = {}
    statements = raw.pop("vendor_statements", [])
    t = Target(_flatten(raw, "", assumed))
    t["vendor_statements"] = statements
    t.assumed = assumed
    perf = t.get("performance") or {}
    if not str(perf.get("source", "")).startswith("https://"):
        raise ValueError("performance: needs a public source URL")
    return t
