# Using BellowsCalc

All examples below assume `bash install.sh` has been run (`bellowscalc ...`).
From a bare checkout, replace `bellowscalc` with `python3 bellowscalc.py`.

Three subcommands, one shared flag set:

* `--units metric|imperial` - default `metric`, on every subcommand
* `--json` - one JSON object on stdout instead of the table, on every subcommand

---

## 1. `air-ratio` - forge air demand

```bash
bellowscalc air-ratio --fuel propane                    # the whole 50-300 mm grid
bellowscalc air-ratio --fuel propane --fire-size 100     # one row
bellowscalc air-ratio --fuel propane --fire-size 100 --units imperial
bellowscalc air-ratio --fuel propane --fire-size 100 --json
```

**Flags**

| Flag | Values | Default |
|---|---|---|
| `--fuel` | `propane`, `natural-gas`, `coke-oven-gas` | required |
| `--fire-size` | 50-300 in 25 mm steps (`50`, `75`, ... `300`) | the whole grid |
| `--units` | `metric`, `imperial` | `metric` |
| `--json` | flag | off |

**What the header tells you**

* *Recommended excess-air ratio (lambda)* - the band the fuel burns clean and
  hot in; the *design point* is the middle of that band.
* *Primary / secondary air split* - the share of the total air delivered through
  the burner's primary air (mixed before the flame) and the secondary air
  (added at the fire).
* *Stoichiometric air demand* - m³ of air per MJ of fuel energy for that gas.

**How a row is derived** (all in `build_air_rows`):

```
stoich_m3h  = burner_output_kw x 3.6 (MJ per kWh) x stoich_air_m3_per_mj
total_m3h   = stoich_m3h x lambda_design          (lambda_design = band midpoint)
primary_m3h = total_m3h x primary_fraction
secondary   = total - primary
```

Imperial prints the flows as CFM (`m3/h / 1.6992`) but **keeps the fire size in
mm**, because the 25 mm grid is a metric shop standard.

## 2. `soak-time` - heat-treat soak

```bash
bellowscalc soak-time --grade 1045 --thickness 25
bellowscalc soak-time --grade 1045 --thickness 25 --process temper
bellowscalc soak-time --grade [redacted] --thickness 6 --units imperial
bellowscalc soak-time --grade 4140 --thickness 38 --json
```

**Flags**

| Flag | Values | Default |
|---|---|---|
| `--grade` | `1045`, `1080`, `4140`, `4340`, `o1`, `d2`, `420`, `440c`, `304` | required (unless `--batch`) |
| `--thickness` | section thickness in millimetres, greater than 0 | required (unless `--batch`) |
| `--process` | `austenitize`, `temper` | `austenitize` |
| `--units` | `metric`, `imperial` | `metric` |
| `--batch` | a file of `grade,thickness,process` rows | off |
| `--json` | flag | off |

**How the numbers are derived** (all in `compute_soak`):

```
soak_min = (soak_base_min + soak_min_per_mm x thickness_mm) x temper_factor
temper_factor = 1.0 for austenitize, the grade's temper_soak_factor for temper
temp_c = austenitize_c for austenitize, temper_c for temper
```

A temper run therefore always soaks longer than the austenitize run at the same
thickness, which is what a shop expects (tempering holds for hours, not
minutes). Soak minutes print as whole minutes; temperature prints as a whole
number of °C or °F.

The card prints the arithmetic it used, so you can check it against your own
furnace log:

```
Soak = (35.0 min base + 1.00 min/mm x 25 mm) x 2.0 temper factor = 70 min
```

For the austenitic grade (`304`) "temper" means a stress-relief anneal: that
grade does not martensite-harden.

### Batch mode

```bash
bellowscalc soak-time --batch examples/parts.csv
```

`examples/parts.csv`:

```
# BellowsCalc batch input: grade,thickness,process
1045,25,austenitize
[redacted],6,austenitize
4140,38,temper
```

* one result line per input row
* blank lines and `#` comment lines are skipped
* a row that fails names its line number and the run continues; the command then
  exits 2 so a script can tell that something was wrong
* a row may omit the process field (2 fields), in which case `--process` (default
  `austenitize`) is used
* `--json` gives `{"results": [{"line": 1, "result": {...}}, {"line": 2, "error": {...}}]}`

## 3. `quench-chart` - quench medium reference

```bash
bellowscalc quench-chart
bellowscalc quench-chart --medium water
bellowscalc quench-chart --family tool
bellowscalc quench-chart --family martensitic-stainless --units imperial
bellowscalc quench-chart --json
```

**Flags**

| Flag | Values | Default |
|---|---|---|
| `--medium` | `brine`, `water`, `polymer`, `oil-fast`, `oil-mar-temper`, `air-still` | every medium |
| `--family` | `carbon`, `low-alloy`, `tool`, `martensitic-stainless`, `austenitic-stainless` | no filter |
| `--units` | `metric`, `imperial` | `metric` |
| `--json` | flag | off |

Each medium prints its cooling-rate band (min-max, one decimal, C/s or F/s), the
steel families it suits, and a one-line handling note. The *suits* column is
read straight from each medium's own `suitable_families` field - it is the single
source of truth for grade-to-medium suitability, so the chart and the data can
never disagree. Every steel family in the grade table is served by at least one
medium, so a filter can never produce an empty table.

Imperial cooling rates are the metric band scaled by 1.8 (C/s to F/s), one
decimal in both.

---

## Validation and exit codes

Bad input never guesses. Every message names the offending flag, lists the
allowed values where there is a list, and points at `--help`:

```
$ bellowscalc air-ratio --fuel coal-gas
error: --fuel: unknown fuel 'coal-gas' (allowed: propane, natural-gas, coke-oven-gas)
hint: run 'bellowscalc --help' for usage.
$ echo $?
2
```

| Code | When |
|---|---|
| 0 | the command succeeded |
| 2 | usage or validation error (unknown flag value, off-grid fire size, non-positive thickness, missing required flag, unreadable `--batch` file, any failed batch row) |
| 1 | unexpected internal failure (add `BELLOWSCALC_DEBUG=1` for the traceback) |

With `--json`, a validation failure still exits 2 but prints a machine-readable
object on stdout:

```json
{
  "tool": "bellowscalc",
  "command": "air-ratio",
  "error": {
    "flag": "--fuel",
    "message": "unknown fuel 'coal-gas'",
    "allowed": ["propane", "natural-gas", "coke-oven-gas"]
  }
}
```

Text results go to stdout, error messages to stderr, so `bellowscalc ... > notes.txt`
works and `bellowscalc ... --json | jq .` is clean.

## Units at a glance

| Quantity | Metric | Imperial |
|---|---|---|
| air flow | m³/h, 1 decimal | CFM = m³/h / 1.6992, 1 decimal |
| fire size | mm (on the 25 mm grid) | mm - the grid is metric by design |
| section thickness | mm | inches = mm / 25.4, 2 decimals |
| temperature | °C, whole degrees | °F = °C x 1.8 + 32, whole degrees |
| cooling rate | °C/s, 1 decimal | °F/s = °C/s x 1.8, 1 decimal |

Units are never persisted: every run starts metric unless you pass `--units`.
