"""GEO code normalization and validation for campaign creation."""

from __future__ import annotations

from app.iso3166_alpha2 import ISO3166_ALPHA2


def normalize_geo_code(raw: str) -> str:
    """Return uppercase ISO 3166-1 alpha-2 code or raise ``ValueError``."""
    stripped = raw.strip()
    if not stripped:
        raise ValueError("geo must not be empty")
    code = stripped.upper()
    if len(code) != 2 or not code.isalpha():
        raise ValueError("geo must be a two-letter ISO 3166-1 alpha-2 code")
    if code not in ISO3166_ALPHA2:
        raise ValueError(f"Unknown geo code: {code}")
    return code
