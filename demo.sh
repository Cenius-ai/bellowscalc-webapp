#!/usr/bin/env bash
# BellowsCalc end-to-end demo - non-interactive, no network, no arguments needed.
#   bash demo.sh
# Every command below is the real CLI; a failure of any expected-success step
# makes the script exit non-zero.
set -uo pipefail
cd "$(dirname "$0")"

PY=("${PYTHON:-python3}")
status=0

step() {
  printf '\n\n%s\n' '============================================================='
  printf '%s\n' "$1"
  printf '%s\n' '============================================================='
}

run() {
  printf '\n$ bellowscalc %s\n' "$*"
  if ! "${PY[@]}" bellowscalc.py "$@"; then
    printf '!! this command failed unexpectedly (exit %d)\n' "$?"
    status=1
  fi
}

expect_usage_error() {
  printf '\n$ bellowscalc %s\n' "$*"
  "${PY[@]}" bellowscalc.py "$@"
  local code=$?
  if [ "$code" -eq 2 ]; then
    printf '(exit %d - usage error, as designed)\n' "$code"
  else
    printf '!! expected exit 2, got %d\n' "$code"
    status=1
  fi
}

step "BellowsCalc - offline forge and heat-treat reference (version)"
run --version

step "1. Forge air-ratio table - one fire size (100 mm grid step)"
run air-ratio --fuel propane --fire-size 100

step "2. Forge air-ratio table - the whole 50-300 mm grid"
run air-ratio --fuel natural-gas

step "3. Same fire in imperial units (air in CFM, fire size still mm)"
run air-ratio --fuel propane --fire-size 100 --units imperial

step "4. Heat-treat soak time - austenitize 1045 at a 25 mm section"
run soak-time --grade 1045 --thickness 25

step "5. Same section, tempering run (longer soak, tempering temperature)"
run soak-time --grade 1045 --thickness 25 --process temper

step "6. Soak time in imperial units (inches, degrees F)"
run soak-time --grade [redacted] --thickness 6 --units imperial

step "7. Soak time as JSON for shop-note scripts"
run soak-time --grade 4140 --thickness 38 --process temper --json

step "8. Quench medium chart - every medium"
run quench-chart

step "9. Quench chart filtered to the media that suit tool steel"
run quench-chart --family tool

step "10. Quench chart in imperial units (F/s)"
run quench-chart --medium water --units imperial

step "11. Bad input fails loudly: unknown fuel, off-grid fire size, unknown units"
expect_usage_error air-ratio --fuel coal-gas
expect_usage_error air-ratio --fuel propane --fire-size 110
expect_usage_error quench-chart --units furlongs

step "12. Batch soak time from a file"
run soak-time --batch examples/parts.csv

step "13. Batch keeps going when one row is wrong (line number reported)"
batch_file="examples/.demo-batch.csv"
printf '1045,25,austenitize\nunobtainium,10,austenitize\nd2,4.5,temper\n' > "$batch_file"
expect_usage_error soak-time --batch "$batch_file"
rm -f "$batch_file"

printf '\n\n%s\n' '-------------------------------------------------------------'
if [ "$status" -eq 0 ]; then
  printf 'Demo finished: every command behaved as documented.\n'
else
  printf 'Demo finished WITH FAILURES - see the !! lines above.\n'
fi
printf 'Help: bellowscalc --help   |   Tests: python3 -m unittest discover -s tests\n'
printf '%s\n' '-------------------------------------------------------------'
exit "$status"
