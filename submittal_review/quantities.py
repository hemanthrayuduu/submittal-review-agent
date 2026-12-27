"""Comparing a required value with a submitted one, in code.

The rule is to say nothing when unsure. `None` sends the question back to the model and the reviewer. A wrong True or
False here would overrule them both.
"""

import re
from typing import Literal

import pint

Rule = Literal["min", "max", "equal", "range"]
TOLERANCE = 0.005  # half a percent, for values that were converted and rounded: 20.7 MPa against 3000 psi

_units = pint.UnitRegistry(autoconvert_offset_to_baseunit=True)
_units.define("mil_thick = 0.001 inch")  # Pint reads a bare "mil" as something else
_units.define("cfm = foot ** 3 / minute")
_units.define("percent_ = [share]")  # kept apart from plain numbers, so 85% never meets 0.85 by accident
_units.define("fpf = [flush]")

# How spec writers spell units, and what Pint calls them. Longest first when matching.
_NAMES = {
    "cfm/sq ft": "cfm/foot**2", "cfm per sq ft": "cfm/foot**2", "cfm per square foot": "cfm/foot**2",
    "cfm/ft2": "cfm/foot**2", "cfm/sf": "cfm/foot**2", "cfm/sq. ft": "cfm/foot**2", "cfm per sq. ft": "cfm/foot**2",
    "cfm": "cfm", "gpm": "gallon/minute", "gph": "gallon/hour", "lpm": "liter/minute", "l/min": "liter/minute",
    "gpf": "gallon/fpf", "lpf": "liter/fpf",
    "psig": "psi", "psi": "psi", "psf": "pound_force/foot**2", "ksi": "1000*psi", "mpa": "megapascal",
    "kpa": "kilopascal", "pa": "pascal", "lbf/in": "pound_force/inch", "lbf": "pound_force",
    "lb/cu ft": "pound/foot**3", "lb/ft3": "pound/foot**3", "pcf": "pound/foot**3", "pounds": "pound", "lbs": "pound",
    "lb": "pound", "kg": "kilogram", "oz": "ounce",
    "inches": "inch", "inch": "inch", "in": "inch", '"': "inch", "\u201d": "inch", "feet": "foot", "foot": "foot",
    "ft": "foot", "'": "foot", "\u2019": "foot", "mils": "mil_thick", "mil": "mil_thick", "mm": "millimeter",
    "cm": "centimeter", "m": "meter", "sq ft": "foot**2", "sf": "foot**2",
    "btu/hr": "btu/hour", "btu/h": "btu/hour", "btuh": "btu/hour", "mbh": "1000*btu/hour",
    "watts": "watt", "w": "watt", "kw": "kilowatt", "volts": "volt", "vac": "volt", "vdc": "volt", "v": "volt",
    "amps": "ampere", "a": "ampere", "hz": "hertz", "hp": "horsepower", "lumens": "lumen", "lm": "lumen",
    "lm/w": "lumen/watt", "lpw": "lumen/watt",
    "degf": "degF", "deg f": "degF", "\u00b0f": "degF", "degrees f": "degF", "degc": "degC", "deg c": "degC",
    "\u00b0c": "degC", "degrees c": "degC", "k": "kelvin",
    "years": "year", "year": "year", "yrs": "year", "yr": "year", "months": "month", "month": "month",
    "days": "day", "day": "day", "hours": "hour", "hour": "hour", "hrs": "hour", "hr": "hour", "minutes": "minute",
    "min": "minute", "percent": "percent_", "%": "percent_",
}  # fmt: skip
_LABELS = {"nrc", "cac", "stc", "cri", "lr", "sri", "r", "u", "shgc", "pg", "dp", "ada"}  # names, not units

_NUMBER = r"\d+(?:\s*-\s*|\s+)\d+/\d+|\d+/\d+|\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d*\.\d+|\d+"
_UNIT = "|".join(re.escape(u) for u in sorted(_NAMES, key=len, reverse=True))
# A bound such as <5 is not a value, and a minus is easily lost on the way. Code stays out of both.
_NOT_PLAIN = re.compile(r"[<>\u2264\u2265\u00b1~]|(?<![^\s(])[-\u2212\u2013](?=\.?\d)")
_VALUE = re.compile(rf"(?P<number>{_NUMBER})\s*(?P<unit>(?:{_UNIT})(?![a-z0-9]))?", re.I)


def compare(required: str, rule: Rule, submitted: str) -> bool | None:
    """Does `submitted` satisfy `required`? None when code cannot tell."""
    if (ratio := _ratio(required)) and (other := _ratio(submitted)):
        return _judge((ratio, ratio), rule, (other, other))
    if (gauge := _gauge(required)) and (other := _gauge(submitted)):
        flipped: Rule = {"min": "max", "max": "min"}.get(rule, rule)  # type: ignore[assignment]
        return _judge((gauge, gauge), flipped, (other, other))
    need, have = _read(required), _read(submitted)
    if not need or not have:
        return None
    (low, high), (got_low, got_high) = need, have
    if len({low.dimensionality, high.dimensionality, got_low.dimensionality, got_high.dimensionality}) != 1:
        return None
    base = low.to_base_units().units
    low, high, got_low, got_high = (value.to(base).magnitude for value in (low, high, got_low, got_high))
    return _judge((low, high), rule, (got_low, got_high))


def _judge(need: tuple[float, float], rule: Rule, have: tuple[float, float]) -> bool | None:
    slack = TOLERANCE * max(abs(need[0]), abs(need[1]))
    if rule == "min":
        ends = {value >= need[0] - slack for value in have}
    elif rule == "max":
        ends = {value <= need[1] + slack for value in have}
    else:  # equal, or inside the range
        ends = {need[0] - slack <= value <= need[1] + slack for value in have}
    return ends.pop() if len(ends) == 1 else None


def _ratio(text: str) -> float | None:
    match = re.fullmatch(r"\D*?(\d+(?:\.\d+)?)\s*(?::|to)\s*1(?!\d)\D*", text.strip())
    return float(match[1]) if match else None


def _gauge(text: str) -> float | None:
    match = re.fullmatch(r"\s*(\d{1,2})\s*-?\s*(?:gauge|ga\.?)\s*", text, re.I)
    return float(match[1]) if match else None


def _read(text: str) -> tuple[pint.Quantity, pint.Quantity] | None:
    """One value as (x, x), a range as (low, high). None for anything else, including leftover words."""
    found = list(_VALUE.finditer(text))
    if len(found) not in (1, 2) or _NOT_PLAIN.search(text):
        return None
    rest = _VALUE.sub(" ", text).lower()
    words = re.findall(r"[a-z]+", rest)
    is_range = len(found) == 2 and (words == ["to"] or (not words and re.search(r"[-\u2013]", rest)))
    if len(found) == 2 and not is_range:
        return None
    if not is_range and any(w not in _LABELS for w in words):
        return None
    units = [m["unit"] for m in found]
    unit = units[-1]
    if any(u and u.lower() != unit.lower() for u in units if unit):
        return None
    try:
        name = _NAMES[unit.lower()] if unit else "dimensionless"
        values = [_units.Quantity(_number(m["number"]), _units.parse_units(name)) if "*" not in name or "**" in name
                  else _number(m["number"]) * _units.parse_expression(name) for m in found]  # fmt: skip
    except (pint.PintError, ValueError, ZeroDivisionError):
        return None
    return values[0], values[-1]


def _number(text: str) -> float:
    text = text.replace(",", "")
    if "/" in text:
        parts = re.split(r"\s*-\s*|\s+", text)
        top, bottom = parts[-1].split("/")
        return (float(parts[0]) if len(parts) == 2 else 0.0) + float(top) / float(bottom)
    return float(text)
