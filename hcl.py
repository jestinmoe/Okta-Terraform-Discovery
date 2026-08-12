"""
hcl.py — helpers for emitting valid Terraform HCL and native import blocks.

Includes a collision-safe slug generator (Terraform resource names must be
unique per type and cannot begin with a digit) and primitives for quoting
strings, building lists, and rendering ``import`` blocks.
"""
from __future__ import annotations

import json
import re
from typing import Any

_NON_IDENT = re.compile(r"[^a-z0-9]")
_MULTI_US = re.compile(r"_+")


class SlugRegistry:
    """Tracks slug collisions per (resource_type). Appends _2, _3, … on repeat."""

    def __init__(self) -> None:
        self._counts: dict[str, int] = {}

    def make(self, resource_type: str, name: str) -> str:
        base = _MULTI_US.sub("_", _NON_IDENT.sub("_", (name or "").lower())).strip("_")
        if base and base[0].isdigit():
            base = f"r_{base}"
        if not base:
            base = "resource"
        key = f"{resource_type}__{base}"
        count = self._counts.get(key, 0) + 1
        self._counts[key] = count
        return base if count == 1 else f"{base}_{count}"


def hcl_str(value: Any) -> str:
    """Quote and escape a value as an HCL string literal."""
    s = "" if value is None else str(value)
    s = s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    return f'"{s}"'


def hcl_list(items: list[Any]) -> str:
    """Render a list of scalars as an HCL string list: ["a", "b"]."""
    return "[" + ", ".join(hcl_str(i) for i in items) + "]"


def hcl_bool(value: Any) -> str:
    """Render a truthy value as an HCL bool literal."""
    if isinstance(value, str):
        return "true" if value.lower() == "true" else "false"
    return "true" if value else "false"


def hcl_num(value: Any, default: Any = 1) -> str:
    """Render a numeric value, falling back to a default when empty/None."""
    if value is None or value == "":
        return str(default)
    return str(value)


def hcl_heredoc_json(obj: Any) -> str:
    """Render a JSON blob as a jsonencode()-friendly quoted string."""
    return hcl_str(json.dumps(obj, separators=(",", ":"), ensure_ascii=False))


def import_block(to: str, resource_id: str) -> str:
    """Render a Terraform 1.5 native import block."""
    return f"\nimport {{\n  to = {to}\n  id = {hcl_str(resource_id)}\n}}\n"
