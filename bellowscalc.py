#!/usr/bin/env python3
"""BellowsCalc - an offline shop-floor reference for blacksmiths.

Three tools live in this one standard-library-only file:

  air-ratio     how much air a forge burner needs at a given fire size and fuel
  soak-time     how hot and how long to soak a steel grade at a section thickness
  quench-chart  which quench medium suits which steel family, and how fast it cools

Output is ASCII-only, monochrome and column-aligned so it can be pasted into
shop notes and diffed by scripts.  Every number comes from the DATA section
below: the tables are indicative shop reference values, not certified mill or
combustion data.

Exit codes: 0 success, 2 usage/validation error, 1 unexpected failure.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import textwrap
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

TOOL_NAME = "bellowscalc"
__version__ = "1.0.0"

EXIT_OK = 0
EXIT_RUNTIME = 1
EXIT_USAGE = 2

HINT = "hint: run 'bellowscalc --help' for usage."

# Presentational constants.  DESIGN.md is the source of truth for the committed
# design direction (monospace, calm-precise, aligned columns, no colour): the
# tool prints no ANSI escape codes at all, so the only design tokens that reach
# the terminal are these layout values.
RULE_CHAR = "-"
HEADER_RULE_CHAR = "="
NOTE_INDENT = "   "
TEXT_WRAP = 72

# One kW for one hour is 3.6 MJ of fuel energy.
MJ_PER_KWH = 3.6

# =============================================================================
# DATA - embedded shop reference tables.  Every printed number comes from here.
# Sources: fuel air demand from standard stoichiometry of the listed gases
# (propane 23.9 m3 air/m3 gas at 92 MJ/m3, methane 9.6/38, coke-oven gas
# 4.3/18); burner outputs are typical naturally-aspirated / blown forge burners
# for the stated fire size; soak coefficients follow the "one hour per inch of
# section" shop rule with a per-grade base; cooling rates are measured band
# ranges for the named media at the stated agitation.
# Indicative only - audit these before trusting them for production work.
# =============================================================================

FIRE_SIZE_GRID_MM: tuple[int, ...] = tuple(range(50, 301, 25))
GRID_STEP_MM = 25

FUELS: tuple[dict, ...] = (
    {"key": "propane", "label": "Propane", "stoich_air_m3_per_mj": 0.26,
     "air_ratio_min": 1.1, "air_ratio_max": 1.25, "primary_fraction": 0.6,
     "note": "Fast hot flame; give it strong primary air or the fire runs rich."},
    {"key": "natural-gas", "label": "Natural gas", "stoich_air_m3_per_mj": 0.252,
     "air_ratio_min": 1.08, "air_ratio_max": 1.2, "primary_fraction": 0.65,
     "note": "Methane; calmest of the three flames and the easiest to trim."},
    {"key": "coke-oven-gas", "label": "Coke-oven gas", "stoich_air_m3_per_mj": 0.243,
     "air_ratio_min": 1.15, "air_ratio_max": 1.3, "primary_fraction": 0.55,
     "note": "Hydrogen-rich; wide lambda band and it over-airs very easily."},
)

FIRE_SIZES: tuple[dict, ...] = (
    {"step_mm": 50, "burner_output_kw": 12.0, "note": "single small blade or punch"},
    {"step_mm": 75, "burner_output_kw": 19.0, "note": "knife-sized fire"},
    {"step_mm": 100, "burner_output_kw": 28.0, "note": "typical blade and tool fire"},
    {"step_mm": 125, "burner_output_kw": 38.0, "note": "two billets at once"},
    {"step_mm": 150, "burner_output_kw": 50.0, "note": "general shop fire"},
    {"step_mm": 175, "burner_output_kw": 63.0, "note": "larger scrolls and tongs"},
    {"step_mm": 200, "burner_output_kw": 78.0, "note": "damascus billet stack"},
    {"step_mm": 225, "burner_output_kw": 94.0, "note": "heavy billet work"},
    {"step_mm": 250, "burner_output_kw": 111.0, "note": "welding heat for big billets"},
    {"step_mm": 275, "burner_output_kw": 130.0, "note": "two-burner fire"},
    {"step_mm": 300, "burner_output_kw": 150.0, "note": "large forge or heat-treat fire"},
)

GRADES: tuple[dict, ...] = (
    {"key": "1045", "label": "AISI 1045", "family": "carbon",
     "austenitize_c": 830, "temper_c": 550, "soak_base_min": 10.0,
     "soak_min_per_mm": 1.0, "temper_soak_factor": 2.0},
    {"key": "1080", "label": "AISI 1080", "family": "carbon",
     "austenitize_c": 800, "temper_c": 400, "soak_base_min": 10.0,
     "soak_min_per_mm": 1.0, "temper_soak_factor": 1.8},
    {"key": "4140", "label": "AISI 4140", "family": "low-alloy",
     "austenitize_c": 845, "temper_c": 560, "soak_base_min": 20.0,
     "soak_min_per_mm": 1.2, "temper_soak_factor": 2.0},
    {"key": "4340", "label": "AISI 4340", "family": "low-alloy",
     "austenitize_c": 830, "temper_c": 570, "soak_base_min": 25.0,
     "soak_min_per_mm": 1.3, "temper_soak_factor": 2.0},
    {"key": "o1", "label": "[redacted] tool steel", "family": "tool",
     "austenitize_c": 790, "temper_c": 200, "soak_base_min": 15.0,
     "soak_min_per_mm": 1.0, "temper_soak_factor": 3.0},
    {"key": "d2", "label": "D2 tool steel", "family": "tool",
     "austenitize_c": 1010, "temper_c": 200, "soak_base_min": 20.0,
     "soak_min_per_mm": 1.2, "temper_soak_factor": 3.0},
    {"key": "420", "label": "420 stainless", "family": "martensitic-stainless",
     "austenitize_c": 1010, "temper_c": 300, "soak_base_min": 20.0,
     "soak_min_per_mm": 1.4, "temper_soak_factor": 2.5},
    {"key": "440c", "label": "440C stainless", "family": "martensitic-stainless",
     "austenitize_c": 1060, "temper_c": 200, "soak_base_min": 25.0,
     "soak_min_per_mm": 1.5, "temper_soak_factor": 2.5},
    {"key": "304", "label": "304 stainless", "family": "austenitic-stainless",
     "austenitize_c": 1080, "temper_c": 870, "soak_base_min": 20.0,
     "soak_min_per_mm": 1.2, "temper_soak_factor": 1.5},
)

QUENCH_MEDIA: tuple[dict, ...] = (
    {"key": "brine", "label": "Brine (10% salt water)",
     "cooling_rate_min_c_per_s": 200.0, "cooling_rate_max_c_per_s": 400.0,
     "suitable_families": ("carbon", "low-alloy",),
     "note": "Fastest medium; agitate hard and rinse the part at once."},
    {"key": "water", "label": "Water (still to mildly agitated)",
     "cooling_rate_min_c_per_s": 30.0, "cooling_rate_max_c_per_s": 120.0,
     "suitable_families": ("carbon", "low-alloy", "austenitic-stainless",),
     "note": "Warm the tank to about 30 C; still water can vapour-blanket."},
    {"key": "polymer", "label": "Polymer (5-15% concentration)",
     "cooling_rate_min_c_per_s": 20.0, "cooling_rate_max_c_per_s": 80.0,
     "suitable_families": ("carbon", "low-alloy", "austenitic-stainless",),
     "note": "Keep the concentration and agitation as the maker specifies."},
    {"key": "oil-fast", "label": "Fast quench oil",
     "cooling_rate_min_c_per_s": 8.0, "cooling_rate_max_c_per_s": 30.0,
     "suitable_families": ("low-alloy", "tool", "martensitic-stainless",),
     "note": "Run at 50-80 C; move the part or the vapour blanket stalls it."},
    {"key": "oil-mar-temper", "label": "Mar-tempering oil",
     "cooling_rate_min_c_per_s": 1.0, "cooling_rate_max_c_per_s": 8.0,
     "suitable_families": ("tool", "martensitic-stainless",),
     "note": "Hold at 150-200 C; flame-proof the area and cover the tank."},
    {"key": "air-still", "label": "Still air",
     "cooling_rate_min_c_per_s": 0.1, "cooling_rate_max_c_per_s": 1.5,
     "suitable_families": ("tool", "martensitic-stainless",),
     "note": "Only for thin sections of air-hardening grades; lay parts flat."},
)
# Family keys are derived from the grade table so the two can never drift.
FAMILY_KEYS: tuple[str, ...] = tuple(
    dict.fromkeys(grade["family"] for grade in GRADES)
)
FUEL_KEYS: tuple[str, ...] = tuple(fuel["key"] for fuel in FUELS)
GRADE_KEYS: tuple[str, ...] = tuple(grade["key"] for grade in GRADES)
MEDIUM_KEYS: tuple[str, ...] = tuple(medium["key"] for medium in QUENCH_MEDIA)
PROCESS_KEYS: tuple[str, ...] = ("austenitize", "temper")

# Printable value lists, built from the tables above so help text cannot drift.
FUEL_LIST = ", ".join(FUEL_KEYS)
GRADE_LIST = ", ".join(GRADE_KEYS)
MEDIUM_LIST = ", ".join(MEDIUM_KEYS)
FAMILY_LIST = ", ".join(FAMILY_KEYS)
STEP_LIST = ", ".join(str(step) for step in FIRE_SIZE_GRID_MM)
PROCESS_LIST = ", ".join(PROCESS_KEYS)

# --- Units ---

@dataclass(frozen=True)
class Units:
    """Conversion factors and rounding rules for one unit system.

    ``displayed = value_in_metric_base / factor`` for lengths and flows and
    ``value_in_metric_base * scale + offset`` for temperatures and rates, so
    every renderer converts the same way.
    """

    name: str
    length_unit: str
    flow_unit: str
    temp_unit: str
    rate_unit: str
    length_mm_per_unit: float
    flow_m3h_per_unit: float
    temp_scale: float
    temp_offset: float
    rate_scale: float
    length_decimals: int
    flow_decimals: int
    temp_decimals: int
    rate_decimals: int


UNITS: dict[str, Units] = {
    "metric": Units(
        name="metric",
        length_unit="mm",
        flow_unit="m3/h",
        temp_unit="C",
        rate_unit="C/s",
        length_mm_per_unit=1.0,
        flow_m3h_per_unit=1.0,
        temp_scale=1.0,
        temp_offset=0.0,
        rate_scale=1.0,
        length_decimals=0,
        flow_decimals=1,
        temp_decimals=0,
        rate_decimals=1,
    ),
    "imperial": Units(
        name="imperial",
        length_unit="in",
        flow_unit="CFM",
        temp_unit="F",
        rate_unit="F/s",
        length_mm_per_unit=25.4,
        flow_m3h_per_unit=1.6992,
        temp_scale=1.8,
        temp_offset=32.0,
        rate_scale=1.8,
        length_decimals=2,
        flow_decimals=1,
        temp_decimals=0,
        rate_decimals=1,
    ),
}
UNIT_KEYS: tuple[str, ...] = tuple(UNITS)
UNIT_LIST = ", ".join(UNIT_KEYS)

# --- Errors and number handling ---

class UsageError(Exception):
    """A validation failure that names the flag and exits with code 2."""

    def __init__(self, flag: str, problem: str, allowed: Sequence[str] = ()) -> None:
        super().__init__(f"{flag}: {problem}")
        self.flag = flag
        self.problem = problem
        self.allowed = tuple(allowed)

    def message(self) -> str:
        text = f"error: {self.flag}: {self.problem}"
        if self.allowed:
            text += f" (allowed: {', '.join(self.allowed)})"
        return text

    def as_dict(self) -> dict:
        return {"flag": self.flag, "message": self.problem, "allowed": list(self.allowed)}


def quantize(value: float, decimals: int) -> float:
    """Round half-up to ``decimals`` places, deterministically and locale-free."""
    exponent = Decimal(1).scaleb(-decimals)
    return float(Decimal(repr(float(value))).quantize(exponent, rounding=ROUND_HALF_UP))


def as_number(value: float, decimals: int) -> float | int:
    """Quantize, returning an int when the quantity is printed without decimals."""
    rounded = quantize(value, decimals)
    return int(rounded) if decimals == 0 else rounded


def fmt(value: float, decimals: int) -> str:
    return f"{value:.{decimals}f}"


# --- Unit conversions ---

def convert_length(mm: float, units: Units) -> float:
    return mm / units.length_mm_per_unit


def convert_flow(m3_per_h: float, units: Units) -> float:
    return m3_per_h / units.flow_m3h_per_unit


def convert_temp(celsius: float, units: Units) -> float:
    return celsius * units.temp_scale + units.temp_offset


def convert_rate(c_per_s: float, units: Units) -> float:
    return c_per_s * units.rate_scale


def present_length(mm: float, units: Units) -> float | int:
    """Section thickness in the active unit, at the precision it is printed.

    Imperial keeps two decimals (0.98 in).  Metric rounds to two decimals and
    drops the trailing zeros, so 25 mm prints as 25 and 4.5 mm keeps its half
    millimetre instead of silently becoming 5 mm.
    """
    if units.name == "metric":
        rounded = quantize(mm, 2)
        return int(rounded) if float(rounded).is_integer() else rounded
    return as_number(convert_length(mm, units), units.length_decimals)


def format_length_text(value: float, units: Units) -> str:
    """Printed form of a value already produced by ``present_length``."""
    if units.name == "metric":
        return fmt(quantize(value, 2), 2).rstrip("0").rstrip(".")
    return fmt(value, units.length_decimals)


# --- Validation - one place, one message shape, exit code 2 ---

def _normalized(raw: str) -> str:
    return raw.strip().lower()


def _lookup(records: Sequence[dict], raw: str, flag: str, kind: str) -> dict:
    key = _normalized(raw)
    for record in records:
        if record["key"] == key:
            return record
    raise UsageError(flag, f"unknown {kind} '{raw}'", [record["key"] for record in records])


def lookup_units(raw: str | None) -> Units:
    if raw is None:
        return UNITS["metric"]
    key = _normalized(raw)
    if key not in UNITS:
        raise UsageError("--units", f"unknown unit system '{raw}'", UNIT_KEYS)
    return UNITS[key]


def lookup_fuel(raw: str | None) -> dict:
    if raw is None:
        raise UsageError("--fuel", "no fuel given", FUEL_KEYS)
    return _lookup(FUELS, raw, "--fuel", "fuel")


def lookup_grade(raw: str | None) -> dict:
    if raw is None:
        raise UsageError("--grade", "no grade given", GRADE_KEYS)
    return _lookup(GRADES, raw, "--grade", "grade")


def lookup_medium(raw: str | None) -> dict:
    if raw is None:
        raise UsageError("--medium", "no medium given", MEDIUM_KEYS)
    return _lookup(QUENCH_MEDIA, raw, "--medium", "medium")


def lookup_family(raw: str | None) -> str:
    if raw is None:
        raise UsageError("--family", "no steel family given", FAMILY_KEYS)
    key = _normalized(raw)
    if key not in FAMILY_KEYS:
        raise UsageError("--family", f"unknown steel family '{raw}'", FAMILY_KEYS)
    return key


def parse_fire_size(raw: str | None) -> int:
    if raw is None:
        raise UsageError("--fire-size", "no fire size given", [str(step) for step in FIRE_SIZE_GRID_MM])
    text = raw.strip()
    if not text.isdigit():
        raise UsageError(
            "--fire-size",
            f"must be a positive whole number of millimetres, got '{raw}'",
        )
    size_mm = int(text)
    if size_mm <= 0:
        raise UsageError(
            "--fire-size",
            f"must be a positive whole number of millimetres, got '{raw}'",
        )
    if size_mm not in FIRE_SIZE_GRID_MM:
        raise UsageError(
            "--fire-size",
            f"{size_mm} mm is not a {GRID_STEP_MM} mm fire-size step",
            [str(step) for step in FIRE_SIZE_GRID_MM],
        )
    return size_mm


def parse_thickness(raw: str | None) -> float:
    if raw is None:
        raise UsageError("--thickness", "no section thickness given")
    try:
        thickness_mm = float(raw.strip())
    except ValueError:
        raise UsageError(
            "--thickness",
            f"must be a positive number of millimetres, got '{raw}'",
        ) from None
    if not math.isfinite(thickness_mm) or thickness_mm <= 0:
        raise UsageError(
            "--thickness",
            f"must be a positive number of millimetres, got '{raw}'",
        )
    if thickness_mm > 2000:
        raise UsageError(
            "--thickness",
            f"{fmt(quantize(thickness_mm, 2), 2)} mm is outside the modelled range (0-2000 mm)",
        )
    return thickness_mm


def parse_process(raw: str | None) -> str:
    if raw is None:
        return "austenitize"
    key = _normalized(raw)
    if key not in PROCESS_KEYS:
        raise UsageError("--process", f"unknown process '{raw}'", PROCESS_KEYS)
    return key


def validate_reference_data() -> None:
    """Fail loudly at boot if the embedded tables have drifted apart."""
    if FIRE_SIZE_GRID_MM != tuple(range(50, 301, GRID_STEP_MM)):
        raise RuntimeError("fire-size grid is not the full 25 mm steps from 50 to 300 mm")
    steps = tuple(entry["step_mm"] for entry in FIRE_SIZES)
    if steps != FIRE_SIZE_GRID_MM:
        raise RuntimeError("FIRE_SIZES does not cover the fire-size grid exactly once")
    for medium in QUENCH_MEDIA:
        for family in medium["suitable_families"]:
            if family not in FAMILY_KEYS:
                raise RuntimeError(
                    f"quench medium '{medium['key']}' names unknown family '{family}'"
                )
    for family in FAMILY_KEYS:
        if not any(family in medium["suitable_families"] for medium in QUENCH_MEDIA):
            raise RuntimeError(f"no quench medium suits the '{family}' family")
    for grade in GRADES:
        if grade["temper_soak_factor"] <= 1.0:
            raise RuntimeError(f"grade '{grade['key']}' would not soak longer when tempered")


# --- Compute - pure functions, no printing, no rounding choices beyond the formula ---

def build_air_rows(fuel: dict, fire_sizes: Sequence[dict]) -> list[dict]:
    """Stoichiometric and split air demand for each fire size, in m3/h."""
    lambda_design = (fuel["air_ratio_min"] + fuel["air_ratio_max"]) / 2.0
    rows = []
    for fire_size in fire_sizes:
        stoich_m3h = fire_size["burner_output_kw"] * MJ_PER_KWH * fuel["stoich_air_m3_per_mj"]
        total_m3h = stoich_m3h * lambda_design
        primary_m3h = total_m3h * fuel["primary_fraction"]
        rows.append(
            {
                "fire_size_mm": fire_size["step_mm"],
                "burner_output_kw": fire_size["burner_output_kw"],
                "stoich_m3h": stoich_m3h,
                "total_m3h": total_m3h,
                "primary_m3h": primary_m3h,
                "secondary_m3h": total_m3h - primary_m3h,
                "lambda_design": lambda_design,
            }
        )
    return rows


def compute_soak(grade: dict, thickness_mm: float, process: str) -> dict:
    """Base-plus-per-mm soak time, multiplied for tempering runs."""
    base_min = grade["soak_base_min"] + grade["soak_min_per_mm"] * thickness_mm
    factor = grade["temper_soak_factor"] if process == "temper" else 1.0
    soak_min = max(1, int(quantize(base_min * factor, 0)))
    temp_c = grade["temper_c"] if process == "temper" else grade["austenitize_c"]
    return {"base_min": base_min, "factor": factor, "soak_min": soak_min, "temp_c": temp_c}


def build_quench_rows(medium_filter: dict | None, family_filter: str | None) -> list[dict]:
    rows = []
    for medium in QUENCH_MEDIA:
        if medium_filter is not None and medium["key"] != medium_filter["key"]:
            continue
        if family_filter is not None and family_filter not in medium["suitable_families"]:
            continue
        rows.append(medium)
    return rows


# =============================================================================
# Present - display-ready values; text and JSON both read these, so the
# rounding of a number can never differ between the two views.
# =============================================================================


def present_air_ratio(
    fuel: dict, fire_sizes: Sequence[dict], units: Units, single_row: bool
) -> dict:
    raw_rows = build_air_rows(fuel, fire_sizes)
    lambda_design = raw_rows[0]["lambda_design"]
    primary_percent = round(fuel["primary_fraction"] * 100)
    rows = []
    for raw in raw_rows:
        total = as_number(convert_flow(raw["total_m3h"], units), units.flow_decimals)
        primary = as_number(convert_flow(raw["primary_m3h"], units), units.flow_decimals)
        secondary = as_number(quantize(total - primary, units.flow_decimals), units.flow_decimals)
        rows.append(
            {
                "fire_size_mm": raw["fire_size_mm"],
                "burner_output_kw": as_number(raw["burner_output_kw"], 1),
                "stoich_air": as_number(convert_flow(raw["stoich_m3h"], units), units.flow_decimals),
                "total_air": total,
                "primary_air": primary,
                "secondary_air": secondary,
            }
        )
    return {
        "tool": TOOL_NAME,
        "command": "air-ratio",
        "units": units.name,
        "flow_unit": units.flow_unit,
        "fire_size_unit": "mm",
        "fuel": fuel["key"],
        "fuel_label": fuel["label"],
        "fuel_note": fuel["note"],
        "stoich_air_m3_per_mj": fuel["stoich_air_m3_per_mj"],
        "lambda_min": fuel["air_ratio_min"],
        "lambda_max": fuel["air_ratio_max"],
        "lambda_design": quantize(lambda_design, 2),
        "primary_percent": primary_percent,
        "secondary_percent": 100 - primary_percent,
        "single_row": single_row,
        "rows": rows,
        "indicative": True,
    }


def present_soak(grade: dict, thickness_mm: float, process: str, units: Units) -> dict:
    computed = compute_soak(grade, thickness_mm, process)
    base_text = fmt(computed["base_min"], 1)
    per_mm_text = fmt(grade["soak_min_per_mm"], 2)
    thickness_text = fmt(thickness_mm, 2).rstrip("0").rstrip(".")
    if process == "temper":
        formula = (
            f"({base_text} min base + {per_mm_text} min/mm x {thickness_text} mm)"
            f" x {fmt(computed['factor'], 1)} temper factor = {computed['soak_min']} min"
        )
    else:
        formula = (
            f"{base_text} min base + {per_mm_text} min/mm x {thickness_text} mm"
            f" = {computed['soak_min']} min"
        )
    return {
        "tool": TOOL_NAME,
        "command": "soak-time",
        "units": units.name,
        "grade": grade["key"],
        "grade_label": grade["label"],
        "family": grade["family"],
        "process": process,
        "thickness": present_length(thickness_mm, units),
        "thickness_unit": units.length_unit,
        "soak_min": computed["soak_min"],
        "temp": as_number(convert_temp(computed["temp_c"], units), units.temp_decimals),
        "temp_unit": units.temp_unit,
        "austenitize_c": grade["austenitize_c"],
        "temper_c": grade["temper_c"],
        "formula": formula,
        "indicative": True,
    }


def present_quench(
    rows: Sequence[dict], units: Units, medium_filter: str | None, family_filter: str | None
) -> dict:
    media = []
    for medium in rows:
        media.append(
            {
                "key": medium["key"],
                "label": medium["label"],
                "cooling_min": as_number(
                    convert_rate(medium["cooling_rate_min_c_per_s"], units), units.rate_decimals
                ),
                "cooling_max": as_number(
                    convert_rate(medium["cooling_rate_max_c_per_s"], units), units.rate_decimals
                ),
                "suitable_families": list(medium["suitable_families"]),
                "note": medium["note"],
            }
        )
    return {
        "tool": TOOL_NAME,
        "command": "quench-chart",
        "units": units.name,
        "rate_unit": units.rate_unit,
        "filter": {"medium": medium_filter, "family": family_filter},
        "media": media,
        "indicative": True,
    }


# --- Render - ASCII grid tables, aligned columns, ASCII-only output ---

def _align_cell(text: str, width: int, align: str) -> str:
    if align == "right":
        return text.rjust(width)
    if align == "center":
        return text.center(width)
    return text.ljust(width)


def format_table(
    headers: Sequence[str],
    rows: Sequence[Sequence[str]],
    aligns: Sequence[str],
    notes: dict[int, str] | None = None,
) -> str:
    """Render an ASCII grid table.  Cells and headers may contain newlines."""
    split_headers = [header.split("\n") for header in headers]
    split_rows = [[cell.split("\n") for cell in row] for row in rows]

    widths: list[int] = []
    for index, header_lines in enumerate(split_headers):
        width = max(len(line) for line in header_lines)
        for row in split_rows:
            for line in row[index]:
                width = max(width, len(line))
        widths.append(width)

    rule = "+" + "+".join(RULE_CHAR * (width + 2) for width in widths) + "+"
    header_rule = "+" + "+".join(HEADER_RULE_CHAR * (width + 2) for width in widths) + "+"
    total_width = sum(widths) + 3 * len(widths) + 1
    inner_width = total_width - 4

    def render_row(cells: Sequence[Sequence[str]]) -> list[str]:
        height = max(len(cell) for cell in cells)
        lines = []
        for line_index in range(height):
            parts = []
            for column, cell in enumerate(cells):
                text = cell[line_index] if line_index < len(cell) else ""
                parts.append(" " + _align_cell(text, widths[column], aligns[column]) + " ")
            lines.append("|" + "|".join(parts) + "|")
        return lines

    lines = [rule]
    lines.extend(render_row(split_headers))
    lines.append(header_rule)
    for row_index, cells in enumerate(split_rows):
        lines.extend(render_row(cells))
        if notes and notes.get(row_index):
            wrap_width = min(TEXT_WRAP, inner_width - len(NOTE_INDENT))
            for chunk in textwrap.wrap(notes[row_index], wrap_width):
                lines.append("| " + (NOTE_INDENT + chunk).ljust(inner_width) + " |")
    lines.append(rule)
    return "\n".join(lines)


def render_air_ratio(payload: dict) -> str:
    units = UNITS[payload["units"]]
    flow_unit = payload["flow_unit"]
    lambda_band = f"{fmt(payload['lambda_min'], 2)} - {fmt(payload['lambda_max'], 2)}"
    lines = [
        f"Forge air-ratio table - {payload['fuel']} ({payload['fuel_label']})",
        "",
        (
            f"Recommended excess-air ratio (lambda) : {lambda_band}"
            f"   [design point {fmt(payload['lambda_design'], 2)}]"
        ),
        (
            f"Primary / secondary air split         : {payload['primary_percent']}% /"
            f" {payload['secondary_percent']}%"
        ),
        (
            "Stoichiometric air demand             : "
            f"{fmt(payload['stoich_air_m3_per_mj'], 3)} m3 per MJ of fuel"
        ),
        f"Fuel note                             : {payload['fuel_note']}",
        "",
    ]
    rows = [
        [
            str(row["fire_size_mm"]),
            fmt(row["burner_output_kw"], 1),
            fmt(row["stoich_air"], units.flow_decimals),
            fmt(row["total_air"], units.flow_decimals),
            fmt(row["primary_air"], units.flow_decimals),
            fmt(row["secondary_air"], units.flow_decimals),
        ]
        for row in payload["rows"]
    ]
    lines.append(
        format_table(
            headers=[
                "Fire size\n(mm)",
                "Burner\n(kW)",
                f"Stoich air\n({flow_unit})",
                f"Total air\n({flow_unit})",
                f"Primary air\n({flow_unit})",
                f"Secondary air\n({flow_unit})",
            ],
            rows=rows,
            aligns=["right"] * 6,
        )
    )
    lines.append("")
    if payload["single_row"]:
        lines.append(
            f"Single row: fire size {payload['rows'][0]['fire_size_mm']} mm"
            f" ({GRID_STEP_MM} mm grid step). Omit --fire-size for the whole grid."
        )
    else:
        lines.append(
            f"{len(payload['rows'])} rows at {GRID_STEP_MM} mm steps"
            f" ({FIRE_SIZE_GRID_MM[0]}-{FIRE_SIZE_GRID_MM[-1]} mm)."
            " Pass --fire-size MM for a single row."
        )
    lines.append("Indicative shop reference data - not certified combustion data.")
    return "\n".join(lines)


def render_soak(payload: dict) -> str:
    units = UNITS[payload["units"]]
    thickness = format_length_text(payload["thickness"], units)
    card_rows = [
        ["Grade", f"{payload['grade_label']} ({payload['grade']})"],
        ["Family", payload["family"]],
        ["Process", payload["process"]],
        ["Section", f"{thickness} {payload['thickness_unit']}"],
        ["Soak temperature", f"{payload['temp']} {payload['temp_unit']}"],
        ["Soak time", f"{payload['soak_min']} min"],
    ]
    lines = [
        f"Heat-treat soak time - {payload['grade_label']} ({payload['family']})",
        "",
        format_table(
            headers=["Field", "Value"],
            rows=card_rows,
            aligns=["left", "left"],
        ),
        "",
        f"Soak = {payload['formula']}",
    ]
    if payload["process"] == "temper":
        lines.append(
            f"Temper at {payload['temp']} {payload['temp_unit']}"
            f" - hold {payload['soak_min']} min, then cool in still air."
        )
    else:
        lines.append(
            f"Austenitize at {payload['temp']} {payload['temp_unit']}"
            " - hold the full soak, then quench."
        )
    lines.append("Indicative reference data - not a certified heat-treat specification.")
    return "\n".join(lines)


def render_quench(payload: dict) -> str:
    units = UNITS[payload["units"]]
    rate_unit = payload["rate_unit"]
    filters = payload["filter"]
    active = [
        f"--{name} {value}" for name, value in filters.items() if value
    ]
    subtitle = "filter: " + ", ".join(active) if active else "filter: none (every medium)"
    lines = [
        f"Quench medium reference chart - {payload['units']} (cooling rate in {rate_unit})",
        (
            f"{len(payload['media'])} "
            f"{'medium' if len(payload['media']) == 1 else 'media'} - {subtitle}"
        ),
    ]
    if units.name != "metric":
        lines.append("Handling notes quote temperatures in C; the bands are in F/s.")
    lines.append("")
    rows = []
    notes: dict[int, str] = {}
    for index, medium in enumerate(payload["media"]):
        rows.append(
            [
                medium["key"],
                (
                    f"{fmt(medium['cooling_min'], units.rate_decimals)} -"
                    f" {fmt(medium['cooling_max'], units.rate_decimals)} {rate_unit}"
                ),
                ", ".join(medium["suitable_families"]),
            ]
        )
        notes[index] = f"note: {medium['note']}"
    lines.append(
        format_table(
            headers=["Medium", "Cooling rate band", "Suits steel families"],
            rows=rows,
            aligns=["left", "left", "left"],
            notes=notes,
        )
    )
    lines.append("")
    lines.append("Indicative shop reference data - not certified cooling-rate data.")
    return "\n".join(lines)


def render_batch_line(index: int, payload: dict | None, error: UsageError | None) -> str:
    if error is not None:
        return f"line {index}: error: {error.flag}: {error.problem}" + (
            f" (allowed: {', '.join(error.allowed)})" if error.allowed else ""
        )
    assert payload is not None
    return (
        f"line {index}: {payload['grade']} {payload['process']}"
        f" {format_length_text(payload['thickness'], UNITS[payload['units']])}"
        f" {payload['thickness_unit']} -> {payload['temp']} {payload['temp_unit']},"
        f" {payload['soak_min']} min"
    )


# --- Command handlers ---

def run_air_ratio(args: argparse.Namespace) -> int:
    units = lookup_units(args.units)
    fuel = lookup_fuel(args.fuel)
    if args.fire_size is None:
        fire_sizes = FIRE_SIZES
        single_row = False
    else:
        size_mm = parse_fire_size(args.fire_size)
        fire_sizes = tuple(entry for entry in FIRE_SIZES if entry["step_mm"] == size_mm)
        single_row = True
    payload = present_air_ratio(fuel, fire_sizes, units, single_row)
    emit(payload, render_air_ratio, args.json)
    return EXIT_OK


def run_soak_time(args: argparse.Namespace) -> int:
    units = lookup_units(args.units)
    if args.batch is not None:
        return run_soak_batch(args, units)
    grade = lookup_grade(args.grade)
    thickness_mm = parse_thickness(args.thickness)
    process = parse_process(args.process)
    payload = present_soak(grade, thickness_mm, process, units)
    emit(payload, render_soak, args.json)
    return EXIT_OK


def run_soak_batch(args: argparse.Namespace, units: Units) -> int:
    path = args.batch
    if not os.path.exists(path):
        raise UsageError("--batch", f"file not found: {path}")
    if os.path.isdir(path):
        raise UsageError("--batch", f"is a directory, not a file: {path}")
    default_process = parse_process(args.process)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            raw_lines = handle.readlines()
    except OSError as exc:
        raise UsageError("--batch", f"cannot read {path}: {exc.strerror or exc}") from exc
    except UnicodeDecodeError as exc:
        raise UsageError("--batch", f"is not UTF-8 text: {path}") from exc

    results = []
    printed = []
    failures = 0
    for line_number, raw_line in enumerate(raw_lines, start=1):
        text = raw_line.strip()
        if not text or text.startswith("#"):
            continue
        fields = [field.strip() for field in text.split(",")]
        error: UsageError | None = None
        payload: dict | None = None
        try:
            if len(fields) < 2 or len(fields) > 3:
                raise UsageError(
                    "--batch",
                    "expected 'grade,thickness,process' rows,"
                    f" got {len(fields)} field(s) on line {line_number}",
                )
            grade = lookup_grade(fields[0])
            thickness_mm = parse_thickness(fields[1])
            process = parse_process(fields[2] if len(fields) == 3 and fields[2] else default_process)
            payload = present_soak(grade, thickness_mm, process, units)
        except UsageError as exc:
            error = exc
            failures += 1
        if error is not None:
            results.append({"line": line_number, "input": text, "error": error.as_dict()})
            printed.append(render_batch_line(line_number, None, error))
        else:
            results.append({"line": line_number, "input": text, "result": payload})
            printed.append(render_batch_line(line_number, payload, None))

    if not results:
        raise UsageError("--batch", f"no data rows in {path} (blank and '#' lines are skipped)")

    if args.json:
        print(
            json.dumps(
                {
                    "tool": TOOL_NAME,
                    "command": "soak-time",
                    "mode": "batch",
                    "batch": path,
                    "units": units.name,
                    "results": results,
                    "failures": failures,
                },
                indent=2,
            )
        )
    else:
        print(f"Batch soak time - {path} ({len(results)} rows, {units.name})")
        print()
        for line in printed:
            print(line)
        print()
        print("Indicative reference data - not a certified heat-treat specification.")
    return EXIT_USAGE if failures else EXIT_OK


def run_quench_chart(args: argparse.Namespace) -> int:
    units = lookup_units(args.units)
    medium = None if args.medium is None else lookup_medium(args.medium)
    family = None if args.family is None else lookup_family(args.family)
    rows = build_quench_rows(medium, family)
    payload = present_quench(rows, units, args.medium, family)
    emit(payload, render_quench, args.json)
    return EXIT_OK


def emit(payload: dict, renderer, as_json: bool) -> None:
    if as_json:
        print(json.dumps(payload, indent=2))
    else:
        print(renderer(payload))


# --- CLI ---

DESCRIPTION = textwrap.dedent(
    """\
    BellowsCalc - offline forge and heat-treat reference for blacksmiths.

    Three tools, one file, no network:
      air-ratio     air demand, lambda band and primary/secondary split for a fuel
      soak-time     soak temperature and soak minutes for a steel grade
      quench-chart  cooling-rate bands and suitable steel families per medium

    Run 'bellowscalc <command> --help' for the flags of one command.
    Reference tables are embedded shop values, not certified mill data.
    """
)

TOP_EPILOG = textwrap.dedent(
    f"""\
    exit codes:
      0  success
      2  usage or validation error (the message names the offending flag)
      1  unexpected internal failure

    examples:
      bellowscalc air-ratio --fuel propane --fire-size 100
      bellowscalc soak-time --grade 1045 --thickness 25 --process temper
      bellowscalc quench-chart --family tool --units imperial
      bellowscalc soak-time --batch examples/parts.csv

    flags by subcommand:
      air-ratio     --fuel KEY ({FUEL_LIST})
                    --fire-size MM ({STEP_LIST}; default: the whole grid)
                    --units SYSTEM ({UNIT_LIST}; default: metric)
                    --json (default: off)
      soak-time     --grade KEY ({GRADE_LIST}; required unless --batch)
                    --thickness MM (millimetres, greater than 0;
                    required unless --batch)
                    --process NAME ({PROCESS_LIST}; default: austenitize)
                    --batch FILE ('grade,thickness,process' rows)
                    --units SYSTEM ({UNIT_LIST}; default: metric)
                    --json (default: off)
      quench-chart  --medium KEY ({MEDIUM_LIST};
                    default: every medium)
                    --family KEY ({FAMILY_LIST};
                    default: no filter)
                    --units SYSTEM ({UNIT_LIST}; default: metric)
                    --json (default: off)

    Fire sizes are limited to the 25 mm grid; a value between steps is
    rejected, never snapped.  Reference values are indicative shop data.
    """
)


class BellowsHelpFormatter(argparse.RawDescriptionHelpFormatter):
    """Help text that never breaks an option key such as 'coke-oven-gas'."""

    def _split_lines(self, text: str, width: int) -> list[str]:
        return textwrap.wrap(text, width, break_on_hyphens=False) or [""]


class BellowsParser(argparse.ArgumentParser):
    """argparse with our own error shape: one message plus the --help hint."""

    def error(self, message: str) -> None:
        self.print_usage(sys.stderr)
        print(f"error: {message}", file=sys.stderr)
        print(HINT, file=sys.stderr)
        raise SystemExit(EXIT_USAGE)


def build_parser() -> argparse.ArgumentParser:
    parser = BellowsParser(
        prog="bellowscalc",
        description=DESCRIPTION,
        epilog=TOP_EPILOG,
        formatter_class=BellowsHelpFormatter,
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"bellowscalc {__version__}",
        help="print the version and exit",
    )
    subparsers = parser.add_subparsers(
        dest="command", metavar="{air-ratio,soak-time,quench-chart}"
    )

    air = subparsers.add_parser(
        "air-ratio",
        help="air demand, lambda band and air split for one fuel",
        description=(
            "Forge air-ratio table: stoichiometric air demand, recommended"
            " excess-air ratio (lambda) band and the primary/secondary air split"
            " for one fuel, either at a single 25 mm fire size or across the"
            " whole 50-300 mm grid."
        ),
        epilog=textwrap.dedent(
            """\
            examples:
              bellowscalc air-ratio --fuel propane --fire-size 100
              bellowscalc air-ratio --fuel natural-gas
              bellowscalc air-ratio --fuel propane --fire-size 100 --units imperial
              bellowscalc air-ratio --fuel propane --fire-size 100 --json

            exit codes: 0 success, 2 usage error, 1 unexpected failure.
            """
        ),
        formatter_class=BellowsHelpFormatter,
    )
    air.add_argument(
        "--fuel",
        metavar="KEY",
        help=f"fuel to size air for; one of: {FUEL_LIST} (required)",
    )
    air.add_argument(
        "--fire-size",
        metavar="MM",
        help=(
            f"fire size in millimetres on the {GRID_STEP_MM} mm grid"
            f" ({STEP_LIST}); default: the whole grid"
        ),
    )
    air.add_argument(
        "--units",
        metavar="SYSTEM",
        default="metric",
        help=f"unit system for the printed air flows: {UNIT_LIST} (default: metric)",
    )
    air.add_argument(
        "--json",
        action="store_true",
        help="emit one JSON object instead of the table (default: off)",
    )

    soak = subparsers.add_parser(
        "soak-time",
        help="soak temperature and soak minutes for a steel grade",
        description=(
            "Heat-treat soak-time calculator: soak temperature and soak minutes"
            " for a steel grade and section thickness, for an austenitize or a"
            " temper run.  A temper run applies the grade's temper-soak factor"
            " and therefore soaks longer at the same thickness."
        ),
        epilog=textwrap.dedent(
            """\
            examples:
              bellowscalc soak-time --grade 1045 --thickness 25
              bellowscalc soak-time --grade 1045 --thickness 25 --process temper
              bellowscalc soak-time --grade [redacted] --thickness 6 --units imperial
              bellowscalc soak-time --batch examples/parts.csv

            --batch rows are plain 'grade,thickness,process' lines; a row that
            fails names its line number and the run continues.  The command
            exits 2 if any row failed.

            exit codes: 0 success, 2 usage error, 1 unexpected failure.
            """
        ),
        formatter_class=BellowsHelpFormatter,
    )
    soak.add_argument(
        "--grade",
        metavar="KEY",
        help=f"steel grade; one of: {GRADE_LIST} (required unless --batch is used)",
    )
    soak.add_argument(
        "--thickness",
        metavar="MM",
        help="section thickness in millimetres, greater than 0 (required unless --batch is used)",
    )
    soak.add_argument(
        "--process",
        metavar="NAME",
        default=None,
        help=f"heat-treat step: {', '.join(PROCESS_KEYS)} (default: austenitize)",
    )
    soak.add_argument(
        "--batch",
        metavar="FILE",
        help="read 'grade,thickness,process' rows from a file instead of --grade/--thickness",
    )
    soak.add_argument(
        "--units",
        metavar="SYSTEM",
        default="metric",
        help=(
            f"unit system: {UNIT_LIST} - thickness prints in inches, temperature"
            " in degrees F (default: metric)"
        ),
    )
    soak.add_argument(
        "--json",
        action="store_true",
        help="emit one JSON object instead of the result card (default: off)",
    )

    quench = subparsers.add_parser(
        "quench-chart",
        help="cooling-rate bands and suitable steel families per medium",
        description=(
            "Quench medium reference chart: cooling-rate band, the steel families"
            " each medium suits and a one-line handling note, filterable by"
            " medium or by steel family."
        ),
        epilog=textwrap.dedent(
            """\
            examples:
              bellowscalc quench-chart
              bellowscalc quench-chart --medium water
              bellowscalc quench-chart --family tool --units imperial
              bellowscalc quench-chart --json

            exit codes: 0 success, 2 usage error, 1 unexpected failure.
            """
        ),
        formatter_class=BellowsHelpFormatter,
    )
    quench.add_argument(
        "--medium",
        metavar="KEY",
        help=f"show only this quench medium; one of: {MEDIUM_LIST} (default: every medium)",
    )
    quench.add_argument(
        "--family",
        metavar="KEY",
        help=f"show only media that suit this steel family; one of: {FAMILY_LIST} (default: no filter)",
    )
    quench.add_argument(
        "--units",
        metavar="SYSTEM",
        default="metric",
        help=f"unit system for the cooling-rate bands: {UNIT_LIST} (default: metric)",
    )
    quench.add_argument(
        "--json",
        action="store_true",
        help="emit one JSON object instead of the chart (default: off)",
    )

    return parser


def dispatch(args: argparse.Namespace) -> int:
    if args.command == "air-ratio":
        return run_air_ratio(args)
    if args.command == "soak-time":
        return run_soak_time(args)
    if args.command == "quench-chart":
        return run_quench_chart(args)
    raise UsageError(
        "command",
        f"unknown subcommand '{args.command}'",
        ("air-ratio", "soak-time", "quench-chart"),
    )


def report_usage_error(args: argparse.Namespace, error: UsageError) -> int:
    as_json = bool(getattr(args, "json", False))
    if as_json:
        print(
            json.dumps(
                {
                    "tool": TOOL_NAME,
                    "command": getattr(args, "command", None),
                    "error": error.as_dict(),
                },
                indent=2,
            )
        )
    else:
        print(error.message(), file=sys.stderr)
        print(HINT, file=sys.stderr)
    return EXIT_USAGE


def main(argv: Iterable[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    if args.command is None:
        parser.print_help()
        return EXIT_OK
    try:
        validate_reference_data()
        return dispatch(args)
    except UsageError as error:
        return report_usage_error(args, error)
    except (BrokenPipeError, KeyboardInterrupt):
        return EXIT_RUNTIME
    except Exception as error:  # last resort: never a bare traceback
        print(f"error: unexpected failure: {type(error).__name__}: {error}", file=sys.stderr)
        print(HINT, file=sys.stderr)
        if os.environ.get("BELLOWSCALC_DEBUG"):
            raise
        return EXIT_RUNTIME


if __name__ == "__main__":
    sys.exit(main())
