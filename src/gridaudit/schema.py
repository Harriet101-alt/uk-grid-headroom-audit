"""Common schema and value parsers shared by every connector."""
import re

COLUMNS = [
    "operator", "site_name", "site_type", "voltage_raw", "voltage_kv", "lat", "lon",
    "parent_bsp", "parent_gsp",
    "firm_capacity_mw", "max_demand_mw", "accepted_demand_mw", "demand_headroom_mw",
    "headroom_unit", "rag", "upstream_constraint", "headroom_net_of_accepted",
    "source_url", "licence", "source_modified", "retrieved_at",
]

_RAG = {"g": "Green", "green": "Green", "a": "Amber", "amber": "Amber", "r": "Red", "red": "Red"}


def to_float(value):
    """Return value as a float, or None if it is blank or not a number."""
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    return None if f != f else f  # NaN -> None


def parse_voltage(label):
    """Return the highest voltage in kV from labels like '132-33', '132 / 33' or '33.0kV'."""
    nums = re.findall(r"\d+(?:\.\d+)?", str(label)) if label is not None else []
    return max(map(float, nums)) if nums else None


def parse_rag(label):
    """Map an operator's rating label to Green, Amber or Red (None if unrecognised)."""
    return _RAG.get(str(label).strip().lower()) if label is not None else None


def parse_constraint(label, keyword=None):
    """Return the upstream-constraint label, or None when it says there is none.

    If `keyword` is given, only labels containing it (e.g. "Upstream") count.
    """
    text = str(label or "").strip()
    if text.lower() in ("", "no", "none", "nan"):
        return None
    return text if keyword is None or keyword.lower() in text.lower() else None


def parse_name(value):
    """Return a cleaned site name, or None if blank."""
    text = str(value).strip() if value is not None else ""
    return None if text.lower() in ("", "nan", "none") else text
