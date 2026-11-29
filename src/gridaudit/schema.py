"""Common schema shared by every operator connector."""
import re

COLUMNS = [
    "operator", "site_name", "site_type", "voltage_raw", "voltage_kv",
    "lat", "lon", "firm_capacity_mw", "max_demand_mw", "accepted_demand_mw",
    "demand_headroom_mw", "rag", "upstream_constraint",
    "source_dataset", "source_url", "licence", "source_modified", "retrieved_at",
]

RAG_MAP = {"g": "Green", "green": "Green", "a": "Amber", "amber": "Amber",
           "r": "Red", "red": "Red"}


def normalise_rag(value):
    """Map operator-specific RAG labels onto Green / Amber / Red (None if unknown)."""
    if value is None:
        return None
    return RAG_MAP.get(str(value).strip().lower())


def normalise_voltage(value):
    """Return the highest voltage in kV from labels such as '132-33', '132 / 33', '33.0kV' or 11.0.

    Returns None when no number can be read. The raw label is kept separately,
    so this never hides the original value.
    """
    if value is None:
        return None
    nums = [float(n) for n in re.findall(r"\d+(?:\.\d+)?", str(value))]
    return max(nums) if nums else None


def to_float(value):
    """Convert to float, treating blanks and non-numbers as missing (None)."""
    if value is None:
        return None
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    return None if f != f else f  # NaN -> None
