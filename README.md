# BellowsCalc — complete Full-stack app command-line tool example app

Clone it. Run it. Own it. **BellowsCalc** is a complete, Apache-2.0-licensed command-line tool in Full-stack app — full source, demo data included. BellowsCalc is a single-file, standard-library-only Python command-line tool for blacksmiths that answers three shop-floor questions from one binary: which forge air ratio and blast to run for a given fuel and fire si…. Self-host BellowsCalc on your own infrastructure, or open it on [cenius.ai](https://cenius.ai/marketplace/p/bellowscalc?ref=gh&utm_campaign=bellowscalc-webapp) to request changes and get a BellowsCalc fresh build.


[![License: Apache 2.0](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE) ![Stack](https://img.shields.io/badge/Stack-Full--stack%20app-3b82f6) [![Built with cenius.ai](https://img.shields.io/badge/Built%20with-cenius.ai-8b5cf6)](https://cenius.ai)

[![Open in cenius.ai](https://img.shields.io/badge/▶%20Open%20%26%20edit%20in-cenius.ai-8b5cf6?style=for-the-badge)](https://cenius.ai/marketplace/p/bellowscalc?ref=gh&utm_campaign=bellowscalc-webapp)

> **▶ [Open & edit in cenius.ai](https://cenius.ai/marketplace/p/bellowscalc?ref=gh&utm_campaign=bellowscalc-webapp)** — one click to an editable workspace: describe changes in plain English, get an instant preview, one-click deploy and host. Modifications made on the platform come with full rebrand & relicense rights.

_Local clone? See [Quick start](#quick-start) below. cenius.ai is the zero-setup path._

## Demo

![BellowsCalc demo — command-line tool built with Full-stack app](.github/media/hero.gif)

▶ **[Video walkthrough](https://cenius.ai/marketplace/p/bellowscalc?ref=gh&utm_campaign=bellowscalc-webapp)** — see the app in action on the cenius.ai project page · [MP4 file](.github/media/demo.mp4)

## Screenshots

<img src=".github/media/shot-1.png" width="32%" alt="BellowsCalc command-line tool screenshot 1"/> <img src=".github/media/shot-2.png" width="32%" alt="BellowsCalc command-line tool screenshot 2"/>

## Features

- Forge air-ratio table
- Heat-treat soak-time calculator
- Quench medium reference chart
- Unit system switching via --unit
- Command shell: dispatch, help and validation

## Quick start

```bash
./install.sh   # installs dependencies + seeds demo data
```

See [`INSTALL.md`](INSTALL.md) for full setup and usage instructions.

## Architecture

Folder layout: `examples/`, `tests/`. Kick off `./install.sh` to pull packages and seed the database, then the app is up. Built in Full-stack app (25 files). For environment-specific setup, see [`INSTALL.md`](INSTALL.md).

## Usage guide

All examples below assume `bash install.sh` has been run (`bellowscalc ...`).
From a bare checkout, replace `bellowscalc` with `python3 bellowscalc.py`.

Three subcommands, one shared flag set:

* `--units metric|imperial` - default `metric`, on every subcommand
* `--json` - one JSON object on stdout instead of the table, on every subcommand

---

### 1. `air-ratio` - forge air demand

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

_Full guide: [`USAGE.md`](USAGE.md)_

## FAQ

### What does it take to self-host BellowsCalc?

`git clone` + `./install.sh` gets you a running instance — the install script provisions dependencies and demo data. Full steps live in [`INSTALL.md`](INSTALL.md); nothing external is needed to try it.

### Can I build a business on BellowsCalc?

Yes — it ships under the Apache-2.0 license, which permits commercial use, modification and redistribution. The full text is in [LICENSE](LICENSE).

### Can I rebrand or white-label BellowsCalc?

Yes. You can edit the source directly under the MIT license, or [remix it on cenius.ai](https://cenius.ai/marketplace/p/bellowscalc?ref=gh&utm_campaign=bellowscalc-webapp) — the platform route grants full rebrand and relicense rights over your derivative.

### What if I want to add features to BellowsCalc without coding?

The easiest route: [visit the project on cenius.ai](https://cenius.ai/marketplace/p/bellowscalc?ref=gh&utm_campaign=bellowscalc-webapp), tell the platform what to change, and collect the updated build. No source-editing needed.

### What powers BellowsCalc under the hood?

The app is built with Full-stack app. What you see in this repo is the full production source, demo data included. Highlights include unit system switching via --unit.

## License & rebranding

Released under the [Apache License 2.0](LICENSE) (© 2026 Cenius AI) — free for personal and commercial use. The Cenius name/logo are trademarks (see NOTICE).

**Need a customized version?** [Remix this app on cenius.ai](https://cenius.ai/marketplace/p/bellowscalc?ref=gh&utm_campaign=bellowscalc-webapp) — modifications made on the platform come with **full rebrand & relicense rights** over your derivative.

## Built with cenius.ai

This entire application — code, design, seeded demo data — was generated on **[cenius.ai](https://cenius.ai)** from a plain-English description.

- 🚀 [Build your own app on cenius.ai](https://cenius.ai)
- 🎛️ [Remix BellowsCalc on the marketplace](https://cenius.ai/marketplace/p/bellowscalc?ref=gh&utm_campaign=bellowscalc-webapp) — open it in a workspace, prompt for changes, and ship your own version.

More open-source apps: [the Cenius-ai catalog](https://github.com/Cenius-ai) · [showcase index](https://github.com/Cenius-ai/showcase)
