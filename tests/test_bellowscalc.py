"""Smoke and contract tests for BellowsCalc.

Run from the project root with either runner:

    python3 -m unittest discover -s tests -v
    python3 -m pytest -q tests
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import bellowscalc as bc  # noqa: E402  (path set up above)

SCRIPT = ROOT / "bellowscalc.py"


def run_cli(*args: str) -> subprocess.CompletedProcess:
    """Run the CLI exactly as a user would, from the project root."""
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        timeout=30,
    )


def table_rows(stdout: str) -> list[str]:
    """Rows between the header rule and the closing rule of a printed table."""
    lines = stdout.splitlines()
    start = next(index for index, line in enumerate(lines) if line.startswith("+==="))
    rows = []
    for line in lines[start + 1 :]:
        if line.startswith("+"):
            break
        if line.startswith("|"):
            rows.append(line)
    return rows


class TestHelpAndUsage(unittest.TestCase):
    def test_help_lists_every_subcommand_and_exits_zero(self) -> None:
        result = run_cli("--help")
        self.assertEqual(result.returncode, 0)
        for command in ("air-ratio", "soak-time", "quench-chart"):
            self.assertIn(command, result.stdout)
        self.assertIn("bellowscalc", result.stdout)

    def test_top_level_help_documents_exit_codes_and_examples(self) -> None:
        stdout = run_cli("--help").stdout
        self.assertIn("exit codes:", stdout)
        for code in ("0  success", "2  usage", "1  unexpected"):
            self.assertIn(code, stdout)
        for command in ("air-ratio --fuel", "soak-time --grade", "quench-chart --family"):
            self.assertIn(command, stdout)

    def test_bare_invocation_prints_help_and_exits_zero(self) -> None:
        result = run_cli()
        self.assertEqual(result.returncode, 0)
        self.assertIn("{air-ratio,soak-time,quench-chart}", result.stdout)

    def test_subcommand_help_lists_every_flag_with_defaults(self) -> None:
        stdin = run_cli("soak-time", "--help").stdout
        for flag in ("--grade", "--thickness", "--process", "--batch", "--units", "--json"):
            self.assertIn(flag, stdin)
        self.assertIn("default: austenitize", stdin)
        self.assertIn("default: metric", stdin)

        air = run_cli("air-ratio", "--help").stdout
        for flag in ("--fuel", "--fire-size", "--units", "--json"):
            self.assertIn(flag, air)
        for fuel in bc.FUEL_KEYS:
            self.assertIn(fuel, air)

        quench = run_cli("quench-chart", "--help").stdout
        for flag in ("--medium", "--family", "--units", "--json"):
            self.assertIn(flag, quench)

    def test_unknown_subcommand_exits_two_and_names_it(self) -> None:
        result = run_cli("forge")
        self.assertEqual(result.returncode, 2)
        self.assertIn("forge", result.stderr)
        self.assertIn("--help", result.stderr)

    def test_version_flag(self) -> None:
        result = run_cli("--version")
        self.assertEqual(result.returncode, 0)
        self.assertIn(bc.__version__, result.stdout)


class TestReferenceData(unittest.TestCase):
    def test_imperial_units_carry_the_documented_factors(self) -> None:
        imperial = bc.UNITS["imperial"]
        self.assertEqual(imperial.flow_m3h_per_unit, 1.6992)
        self.assertEqual(imperial.temp_scale, 1.8)
        self.assertEqual(imperial.temp_offset, 32)
        self.assertEqual(imperial.flow_decimals, 1)
        self.assertEqual(imperial.temp_decimals, 0)
        self.assertEqual(imperial.rate_scale, 1.8)

    def test_metric_units_are_the_identity(self) -> None:
        metric = bc.UNITS["metric"]
        self.assertEqual(metric.flow_m3h_per_unit, 1.0)
        self.assertEqual(metric.temp_scale, 1.0)
        self.assertEqual(metric.temp_offset, 0.0)

    def test_fire_size_grid_is_every_25_mm_step_from_50_to_300(self) -> None:
        self.assertEqual(bc.FIRE_SIZE_GRID_MM, tuple(range(50, 301, 25)))
        self.assertEqual(
            tuple(entry["step_mm"] for entry in bc.FIRE_SIZES), bc.FIRE_SIZE_GRID_MM
        )

    def test_every_suitable_family_matches_a_grade_family(self) -> None:
        grade_families = {grade["family"] for grade in bc.GRADES}
        for medium in bc.QUENCH_MEDIA:
            self.assertTrue(medium["suitable_families"], medium["key"])
            for family in medium["suitable_families"]:
                self.assertIn(family, grade_families)

    def test_every_family_is_served_by_at_least_one_medium(self) -> None:
        for family in bc.FAMILY_KEYS:
            self.assertTrue(
                any(family in medium["suitable_families"] for medium in bc.QUENCH_MEDIA),
                family,
            )

    def test_embedded_tables_pass_their_own_validation(self) -> None:
        bc.validate_reference_data()  # raises on drift

    def test_temper_always_soaks_longer_than_austenitize(self) -> None:
        for grade in bc.GRADES:
            austenitize = bc.compute_soak(grade, 25.0, "austenitize")
            temper = bc.compute_soak(grade, 25.0, "temper")
            self.assertGreater(temper["soak_min"], austenitize["soak_min"], grade["key"])
            self.assertEqual(temper["temp_c"], grade["temper_c"])


class TestAirRatio(unittest.TestCase):
    def test_single_fire_size_row(self) -> None:
        result = run_cli("air-ratio", "--fuel", "propane", "--fire-size", "100")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("propane", result.stdout)
        self.assertIn("1.10 - 1.25", result.stdout)
        rows = table_rows(result.stdout)
        self.assertEqual(len(rows), 1)
        cells = [cell.strip() for cell in rows[0].strip("|").split("|")]
        self.assertEqual(cells[0], "100")
        # stoichiometric, total, primary and secondary air all print with one decimal
        for cell in cells[2:]:
            self.assertRegex(cell, r"^\d+\.\d$")

    def test_whole_grid_when_fire_size_is_omitted(self) -> None:
        result = run_cli("air-ratio", "--fuel", "natural-gas")
        self.assertEqual(result.returncode, 0, result.stderr)
        rows = table_rows(result.stdout)
        self.assertEqual(len(rows), len(bc.FIRE_SIZE_GRID_MM))
        sizes = [row.strip("|").split("|")[0].strip() for row in rows]
        self.assertEqual(sizes[0], "50")
        self.assertEqual(sizes[-1], "300")

    def test_primary_and_secondary_add_up_to_total(self) -> None:
        payload = bc.present_air_ratio(
            bc.FUELS[0], bc.FIRE_SIZES, bc.UNITS["metric"], single_row=False
        )
        for row in payload["rows"]:
            self.assertAlmostEqual(
                row["primary_air"] + row["secondary_air"], row["total_air"], places=6
            )
            self.assertGreater(row["stoich_air"], 0)

    def test_every_fuel_renders(self) -> None:
        for fuel in bc.FUEL_KEYS:
            result = run_cli("air-ratio", "--fuel", fuel, "--fire-size", "150")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn(fuel, result.stdout)


class TestSoakTime(unittest.TestCase):
    def test_austenitize_card(self) -> None:
        result = run_cli("soak-time", "--grade", "1045", "--thickness", "25")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("830 C", result.stdout)
        self.assertIn("35 min", result.stdout)
        self.assertIn("25 mm", result.stdout)
        self.assertIn("carbon", result.stdout)

    def test_temper_card_soaks_longer(self) -> None:
        austenitize = run_cli("soak-time", "--grade", "1045", "--thickness", "25")
        temper = run_cli(
            "soak-time", "--grade", "1045", "--thickness", "25", "--process", "temper"
        )
        self.assertEqual(temper.returncode, 0, temper.stderr)
        self.assertIn("550 C", temper.stdout)
        self.assertIn("70 min", temper.stdout)
        self.assertNotIn("35 min", temper.stdout)
        self.assertIn("35 min", austenitize.stdout)

    def test_every_grade_renders_either_process(self) -> None:
        for grade in bc.GRADE_KEYS:
            for process in bc.PROCESS_KEYS:
                result = run_cli(
                    "soak-time",
                    "--grade",
                    grade,
                    "--thickness",
                    "12",
                    "--process",
                    process,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("min", result.stdout)

    def test_fractional_thickness_keeps_its_half_millimetre(self) -> None:
        result = run_cli("soak-time", "--grade", "1045", "--thickness", "4.5")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("4.5 mm", result.stdout)


class TestQuenchChart(unittest.TestCase):
    def test_full_chart_lists_every_medium(self) -> None:
        result = run_cli("quench-chart")
        self.assertEqual(result.returncode, 0, result.stderr)
        for medium in bc.MEDIUM_KEYS:
            self.assertIn(medium, result.stdout)
        self.assertIn("C/s", result.stdout)
        self.assertIn("martensitic-stainless", result.stdout)
        self.assertIn("note:", result.stdout)
        self.assertEqual(len(table_rows(result.stdout)), len(bc.QUENCH_MEDIA) * 2)

    def test_medium_filter_prints_one_row(self) -> None:
        result = run_cli("quench-chart", "--medium", "water")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("water", result.stdout)
        self.assertNotIn("brine", result.stdout)
        self.assertNotIn("air-still", result.stdout)

    def test_family_filter_only_prints_suitable_media(self) -> None:
        result = run_cli("quench-chart", "--family", "tool")
        self.assertEqual(result.returncode, 0, result.stderr)
        expected = [
            medium["key"]
            for medium in bc.QUENCH_MEDIA
            if "tool" in medium["suitable_families"]
        ]
        for medium in bc.MEDIUM_KEYS:
            if medium in expected:
                self.assertIn(medium, result.stdout)
            else:
                self.assertNotIn(medium, result.stdout)

    def test_every_family_filter_returns_rows(self) -> None:
        for family in bc.FAMILY_KEYS:
            result = run_cli("quench-chart", "--family", family)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(table_rows(result.stdout), family)


class TestImperialUnits(unittest.TestCase):
    def test_air_flows_print_in_cfm_and_fire_size_stays_mm(self) -> None:
        metric = run_cli("air-ratio", "--fuel", "propane", "--fire-size", "100")
        imperial = run_cli(
            "air-ratio", "--fuel", "propane", "--fire-size", "100", "--units", "imperial"
        )
        self.assertEqual(imperial.returncode, 0, imperial.stderr)
        self.assertIn("CFM", imperial.stdout)
        self.assertIn("(mm)", imperial.stdout)
        metric_cells = [c.strip() for c in table_rows(metric.stdout)[0].strip("|").split("|")]
        imperial_cells = [
            c.strip() for c in table_rows(imperial.stdout)[0].strip("|").split("|")
        ]
        self.assertEqual(imperial_cells[0], "100")
        # CFM = m3/h / 1.6992
        self.assertAlmostEqual(
            float(imperial_cells[2]), float(metric_cells[2]) / 1.6992, delta=0.2
        )
        for cell in imperial_cells[2:]:
            self.assertRegex(cell, r"^\d+\.\d$")

    def test_soak_prints_inches_and_whole_degrees_f(self) -> None:
        result = run_cli(
            "soak-time", "--grade", "1045", "--thickness", "25", "--units", "imperial"
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("0.98 in", result.stdout)
        self.assertIn("1526 F", result.stdout)  # 830 C * 1.8 + 32

    def test_quench_bands_scale_by_1_8(self) -> None:
        metric = run_cli("quench-chart")
        imperial = run_cli("quench-chart", "--units", "imperial")
        self.assertEqual(imperial.returncode, 0, imperial.stderr)
        self.assertIn("F/s", imperial.stdout)
        self.assertNotIn("C/s", imperial.stdout)
        def bands(output: str) -> dict[str, float]:
            found = {}
            for row in table_rows(output):
                cells = [cell.strip() for cell in row.strip("|").split("|")]
                if len(cells) != 3 or not cells[1].endswith(("C/s", "F/s")):
                    continue  # skip the indented note lines
                found[cells[0]] = float(cells[1].split()[0])
            return found

        metric_bands = bands(metric.stdout)
        self.assertEqual(len(metric_bands), len(bc.QUENCH_MEDIA))
        for row in table_rows(imperial.stdout):
            cells = [cell.strip() for cell in row.strip("|").split("|")]
            if len(cells) != 3 or not cells[1].endswith("F/s"):
                continue
            imperial_min = float(cells[1].split()[0])
            self.assertAlmostEqual(
                imperial_min, metric_bands[cells[0]] * 1.8, delta=0.2, msg=cells[0]
            )


class TestValidation(unittest.TestCase):
    def assert_usage_error(self, *args: str, flag: str, expected: str = "") -> None:
        result = run_cli(*args)
        self.assertEqual(result.returncode, 2, f"{args} -> {result.returncode}")
        self.assertIn(flag, result.stderr)
        self.assertIn("--help", result.stderr)
        if expected:
            self.assertIn(expected, result.stderr)

    def test_unknown_fuel(self) -> None:
        self.assert_usage_error(
            "air-ratio",
            "--fuel",
            "bogus",
            flag="--fuel",
            expected="propane, natural-gas, coke-oven-gas",
        )

    def test_fire_size_between_steps_lists_the_grid(self) -> None:
        self.assert_usage_error(
            "air-ratio",
            "--fuel",
            "propane",
            "--fire-size",
            "110",
            flag="--fire-size",
            expected="50, 75, 100, 125, 150, 175, 200, 225, 250, 275, 300",
        )

    def test_fire_size_not_numeric(self) -> None:
        self.assert_usage_error(
            "air-ratio",
            "--fuel",
            "propane",
            "--fire-size",
            "abc",
            flag="--fire-size",
            expected="positive whole number of millimetres",
        )

    def test_fire_size_negative(self) -> None:
        self.assert_usage_error(
            "air-ratio",
            "--fuel",
            "propane",
            "--fire-size=-50",
            flag="--fire-size",
            expected="positive whole number of millimetres",
        )

    def test_unknown_grade(self) -> None:
        self.assert_usage_error(
            "soak-time",
            "--grade",
            "unobtainium",
            "--thickness",
            "25",
            flag="--grade",
            expected="1045",
        )

    def test_zero_thickness(self) -> None:
        self.assert_usage_error(
            "soak-time",
            "--grade",
            "1045",
            "--thickness",
            "0",
            flag="--thickness",
            expected="positive number of millimetres",
        )

    def test_non_numeric_thickness(self) -> None:
        self.assert_usage_error(
            "soak-time",
            "--grade",
            "1045",
            "--thickness",
            "thick",
            flag="--thickness",
        )

    def test_unknown_process(self) -> None:
        self.assert_usage_error(
            "soak-time",
            "--grade",
            "1045",
            "--thickness",
            "25",
            "--process",
            "quench",
            flag="--process",
            expected="austenitize, temper",
        )

    def test_unknown_medium(self) -> None:
        self.assert_usage_error(
            "quench-chart", "--medium", "beer", flag="--medium", expected="brine"
        )

    def test_unknown_family(self) -> None:
        self.assert_usage_error(
            "quench-chart", "--family", "plastics", flag="--family", expected="carbon"
        )

    def test_unknown_units(self) -> None:
        self.assert_usage_error(
            "quench-chart", "--units", "furlongs", flag="--units", expected="metric, imperial"
        )

    def test_missing_required_flag_names_it(self) -> None:
        self.assert_usage_error("air-ratio", flag="--fuel")
        self.assert_usage_error("soak-time", flag="--grade")

    def test_errors_go_to_stderr_not_stdout(self) -> None:
        result = run_cli("air-ratio", "--fuel", "bogus")
        self.assertEqual(result.stdout, "")
        self.assertIn("--fuel", result.stderr)


class TestJsonMode(unittest.TestCase):
    def test_soak_json_carries_the_text_view_numbers(self) -> None:
        text = run_cli("soak-time", "--grade", "1045", "--thickness", "25")
        result = run_cli("soak-time", "--grade", "1045", "--thickness", "25", "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["grade"], "1045")
        self.assertEqual(payload["process"], "austenitize")
        self.assertEqual(payload["units"], "metric")
        self.assertEqual(payload["soak_min"], 35)
        self.assertEqual(payload["temp"], 830)
        self.assertEqual(payload["thickness"], 25)
        self.assertIn(f"{payload['soak_min']} min", text.stdout)
        self.assertIn(f"{payload['temp']} C", text.stdout)

    def test_air_ratio_json_matches_the_printed_rows(self) -> None:
        result = run_cli(
            "air-ratio", "--fuel", "propane", "--fire-size", "100", "--units", "imperial", "--json"
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["units"], "imperial")
        self.assertEqual(payload["flow_unit"], "CFM")
        self.assertEqual(len(payload["rows"]), 1)
        row = payload["rows"][0]
        self.assertEqual(row["fire_size_mm"], 100)
        for key in ("stoich_air", "total_air", "primary_air", "secondary_air"):
            self.assertIsInstance(row[key], float)
            self.assertEqual(row[key], round(row[key], 1))

    def test_quench_json_matches_the_chart(self) -> None:
        result = run_cli("quench-chart", "--family", "tool", "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["filter"]["family"], "tool")
        self.assertEqual(len(payload["media"]), 3)
        for medium in payload["media"]:
            self.assertIn("tool", medium["suitable_families"])
            self.assertLess(medium["cooling_min"], medium["cooling_max"])

    def test_json_error_object_names_the_flag(self) -> None:
        result = run_cli("air-ratio", "--fuel", "bogus", "--json")
        self.assertEqual(result.returncode, 2)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["error"]["flag"], "--fuel")
        self.assertIn("bogus", payload["error"]["message"])
        self.assertIn("propane", payload["error"]["allowed"])

    def test_text_mode_validation_error_is_not_json(self) -> None:
        result = run_cli("air-ratio", "--fuel", "bogus")
        with self.assertRaises(json.JSONDecodeError):
            json.loads(result.stdout or "not json")


class TestBatch(unittest.TestCase):
    def _write(self, text: str) -> str:
        handle = tempfile.NamedTemporaryFile(
            "w", suffix=".csv", delete=False, encoding="utf-8"
        )
        handle.write(text)
        handle.close()
        self.addCleanup(Path(handle.name).unlink)
        return handle.name

    def test_three_rows_produce_three_results(self) -> None:
        path = self._write("1045,25,austenitize\no1,6,temper\n4140,38,austenitize\n")
        result = run_cli("soak-time", "--batch", path)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(sum(1 for line in result.stdout.splitlines() if line.startswith("line ")), 3)

    def test_bad_row_names_its_line_and_the_run_continues(self) -> None:
        path = self._write("1045,25,austenitize\nunobtainium,10,austenitize\no1,6\n")
        result = run_cli("soak-time", "--batch", path)
        self.assertEqual(result.returncode, 2)
        lines = [line for line in result.stdout.splitlines() if line.startswith("line ")]
        self.assertEqual(len(lines), 3)
        self.assertIn("line 2: error:", lines[1])
        self.assertIn("--grade", lines[1])
        self.assertIn("line 3:", lines[2])
        self.assertNotIn("error", lines[2])

    def test_missing_batch_file_exits_two_naming_the_flag(self) -> None:
        result = run_cli("soak-time", "--batch", "does-not-exist.csv")
        self.assertEqual(result.returncode, 2)
        self.assertIn("--batch", result.stderr)
        self.assertIn("does-not-exist.csv", result.stderr)

    def test_batch_json_reports_per_line_results(self) -> None:
        path = self._write("1045,25,austenitize\nbogus,10,austenitize\n")
        result = run_cli("soak-time", "--batch", path, "--json")
        self.assertEqual(result.returncode, 2)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["mode"], "batch")
        self.assertEqual(len(payload["results"]), 2)
        self.assertEqual(payload["results"][0]["result"]["soak_min"], 35)
        self.assertEqual(payload["results"][1]["error"]["flag"], "--grade")

    def test_shipped_example_batch_file_runs(self) -> None:
        result = run_cli("soak-time", "--batch", str(ROOT / "examples" / "parts.csv"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            sum(1 for line in result.stdout.splitlines() if line.startswith("line ")), 5
        )


class TestUnitsConversion(unittest.TestCase):
    def test_temperature_and_rate_conversion(self) -> None:
        self.assertAlmostEqual(bc.convert_temp(830, bc.UNITS["imperial"]), 1526.0)
        self.assertAlmostEqual(bc.convert_rate(10.0, bc.UNITS["imperial"]), 18.0)
        self.assertAlmostEqual(bc.convert_flow(1.6992, bc.UNITS["imperial"]), 1.0)

    def test_quantize_is_half_up_and_locale_free(self) -> None:
        self.assertEqual(bc.quantize(0.25, 1), 0.3)
        self.assertEqual(bc.quantize(2.5, 0), 3)
        self.assertEqual(bc.quantize(-1.25, 1), -1.3)

    def test_output_is_ascii_only(self) -> None:
        for args in (
            ("air-ratio", "--fuel", "propane"),
            ("soak-time", "--grade", "1045", "--thickness", "25"),
            ("quench-chart",),
        ):
            result = run_cli(*args)
            self.assertEqual(result.returncode, 0, result.stderr)
            result.stdout.encode("ascii")  # raises UnicodeEncodeError if not


if __name__ == "__main__":
    unittest.main()
