#!/usr/bin/env bash
# BellowsCalc installer: project-level dependencies only, then EXIT.
# It never starts a server (BellowsCalc is a CLI) and never touches system
# packages: Python 3.9+ must already be present (see INSTALL.md).
set -euo pipefail
cd "$(dirname "$0")"

PYTHON="${PYTHON:-python3}"

echo "[1/3] Upgrading pip, setuptools and wheel"
"$PYTHON" -m pip install --upgrade pip setuptools wheel

echo "[2/3] Installing project dependencies (stdlib only - this is a no-op)"
"$PYTHON" -m pip install -r requirements.txt

echo "[3/3] Installing the bellowscalc console script (editable)"
"$PYTHON" -m pip install --no-build-isolation -e .

echo "Self-check: importing the module and running one command"
"$PYTHON" -c "import bellowscalc; bellowscalc.validate_reference_data()"
"$PYTHON" bellowscalc.py soak-time --grade 1045 --thickness 25 >/dev/null

echo
echo "BellowsCalc is installed."
echo "  Run:  python3 bellowscalc.py --help    (or: bellowscalc --help)"
echo "  Demo: bash demo.sh"
echo "  Test: python3 -m unittest discover -s tests"
