# BellowsCalc - committed design direction

Source of truth for how this tool looks. BellowsCalc is a terminal product
(`cli` archetype), so the "surface" is text on a terminal rather than CSS: the
tokens below are the ones the renderers in `bellowscalc.py` actually consume.

## Tokens

| Token | Value | Where it is used |
|---|---|---|
| Accent | `oklch(0.58 0.12 156)` / `#2e8f5b` | reserved for the single primary-status signal (a passing self-check, the "design point" marker). Never the only carrier of meaning. |
| Surface | terminal dark - the tool prints no background, no ANSI SGR, no colour at all | every screen |
| Rule | `-` for table rules, `=` for the header rule, `+` at every junction | `format_table()` |
| Cell padding | one space either side of a cell | `format_table()` |
| Note indent | three spaces inside a full-width table line | `NOTE_INDENT` |
| Wrap width | 72 columns for handling notes | `TEXT_WRAP` |
| Type | system monospace only - the terminal's font, no font loading, no icons | every screen |
| Density | compact: no blank line inside a table, exactly one blank line between blocks | every renderer |
| Accent hex for non-CSS consumers | `#2e8f5b` | any future canvas/chart context; never pass an `oklch()` string to a library that cannot parse it |

## Commitments

* **Style family: calm-precise.** Headers state the tool, the fuel/grade/unit
  context and the units of every column; nothing is abbreviated away.
* **Alignment is the design.** Every table is a real ASCII grid with fixed
  column widths, right-aligned numbers and left-aligned text, so two runs diff
  cleanly and columns never drift as values grow.
* **One accent, no colour-only signal.** The tool emits no ANSI escape codes
  (a hard non-functional requirement: output is pasted into shop notes and
  piped to files). Status is carried by words - `error:`, `note:`, `hint:` -
  never by colour, so it survives a monochrome log.
* **Box-drawing separators, ASCII realisation.** The committed shape language is
  "monospace, no chrome, box-drawing separators". Because output must be pure
  ASCII, boxes are drawn with `+`, `-` and `=` instead of Unicode line glyphs.
  Same skeleton, same information, copy-paste safe on any terminal.
* **Help-first.** `bellowscalc` with no arguments prints the full help and exits
  0; every subcommand carries its own examples, defaults and exit-code table.
* **Layout skeleton.** Header block (context lines, aligned on a colon column) ->
  aligned table -> footer note stating the data is indicative. No card grids, no
  top-nav, no decorative banners.
* **Shape consistency.** Every surface uses the same rule characters, the same
  one-space cell padding and the same header rule, so the three tools read as
  one product.

## Verification

`python3 -m unittest discover -s tests` asserts the properties this direction
depends on: ASCII-only output, one decimal on flows and rates, whole degrees and
minutes, fixed-width table rows, and error text that names the flag.
