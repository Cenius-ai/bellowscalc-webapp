#!/usr/bin/env python3
"""Entry-point shim so the tool can be run without installing anything.

    python3 main.py --help
    python3 main.py soak-time --grade 1045 --thickness 25

is exactly the same program as

    python3 bellowscalc.py --help
    bellowscalc soak-time --grade 1045 --thickness 25

The tool itself is the single file bellowscalc.py; this shim only exists so a
fresh checkout has a conventional `main.py` entry point as well.
"""

import sys

from bellowscalc import main

if __name__ == "__main__":
    sys.exit(main())
