"""Normalize alias strings for entity_aliases.alias_normalized."""

from __future__ import annotations

import re

_FC_SUFFIX = re.compile(
    r"[\s_]*(?:f\.?\s*c\.?|afc|sc)$",
    re.IGNORECASE,
)


def normalize_alias(value: str) -> str:
    return " ".join(value.casefold().split())


def derive_aliases(canonical_name: str, entity_type: str) -> list[str]:
    """Build a small alias set from a wiki-style title."""
    aliases = [canonical_name.strip()]
    without_fc = _FC_SUFFIX.sub("", canonical_name.strip()).strip(" _-")
    if without_fc and without_fc != canonical_name.strip():
        aliases.append(without_fc)

    if entity_type == "team":
        # "토트넘 홋스퍼" → also "토트넘"
        parts = without_fc.split()
        if len(parts) >= 2 and len(parts[0]) >= 2:
            aliases.append(parts[0])

    # De-dupe while preserving order (by normalized form).
    seen: set[str] = set()
    unique: list[str] = []
    for alias in aliases:
        key = normalize_alias(alias)
        if not key or key in seen:
            continue
        seen.add(key)
        unique.append(alias)
    return unique
