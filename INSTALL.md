# Installing BellowsCalc

BellowsCalc is a CLI tool, not a service: nothing listens on a port, there is no
database to migrate and no seed step - the reference tables are embedded in
`bellowscalc.py`.

## 1. Prerequisites (check these yourself, the installer will not)

* Python 3.9 or newer. Check with:

  ```bash
  python3 --version
  ```

* That is the entire list. No compilers, no system libraries, no database, no
  network access at run time.

## 2. Package manager

**pip** (the Python packaging tool that ships with Python). There is no
lockfile to resolve because the project has zero third-party dependencies:
[`requirements.txt`](requirements.txt) is deliberately a no-op comment file.

## 3. Install (one command, idempotent, exits when done)

```bash
bash install.sh
```

It runs, in order:

1. `python3 -m pip install --upgrade pip setuptools wheel`
2. `python3 -m pip install -r requirements.txt` (no-op - stdlib only)
3. `python3 -m pip install --no-build-isolation -e .` (installs the
   `bellowscalc` console script declared in `pyproject.toml`)
4. a self-check that imports the module, validates the embedded tables and runs
   one real command

It installs **project-level dependencies only** - no `sudo`, no `apt`, no
system service. It is safe to re-run. It exits; it never starts a long-running
process.

Prefer no install at all? Skip this step entirely - `python3 bellowscalc.py`
(or the shim `python3 main.py`) works from the checkout.

## 4. Verify the install

```bash
bellowscalc --version
bellowscalc soak-time --grade 1045 --thickness 25
```

Without the console script:

```bash
python3 bellowscalc.py --version
python3 bellowscalc.py soak-time --grade 1045 --thickness 25
```

Expected: `bellowscalc 1.0.0`, then a result card showing 830 C and 35 min.

## 5. Run

There is no server and no daemon. Every command is one short-lived process:

```bash
bellowscalc --help
bellowscalc air-ratio --fuel propane --fire-size 100
bellowscalc soak-time --grade [redacted] --thickness 6 --units imperial
bellowscalc quench-chart --family tool
```

See [USAGE.md](USAGE.md) for the full walkthrough of every flag.

## 6. Demo and tests

```bash
bash demo.sh                              # recordable end-to-end demo, no arguments
python3 -m unittest discover -s tests -v  # the test suite
```

## 7. Uninstall

```bash
python3 -m pip uninstall bellowscalc
```

Nothing else is written outside the project directory: no config file, no state
directory, no cache.

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `error: --fire-size: ... is not a 25 mm fire-size step` | fire sizes are restricted to the 25 mm grid from 50 to 300 mm; the message lists every allowed step. Values between steps are rejected on purpose, never snapped. |
| `error: --fire-size: must be a positive whole number of millimetres` | pass a whole number, e.g. `--fire-size 100` (for a negative test value use `--fire-size=-50` so the shell does not eat the dash) |
| `error: --units: unknown unit system 'furlongs'` | only `metric` and `imperial` exist |
| `bellowscalc: command not found` | the console script is not on `PATH`; run `python3 bellowscalc.py ...` or re-run `bash install.sh` |
| An unexpected failure, exit code 1 | re-run the same command with `BELLOWSCALC_DEBUG=1` in front of it to see the Python traceback |
