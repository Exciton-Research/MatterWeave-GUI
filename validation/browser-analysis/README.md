# Browser-only GUI migration

The browser now hosts the scientific tools previously exposed by the removed
Tk modules: experiment filters, replica/paired comparisons, thermal sampling,
four-state results, curvature diagnostics and scientific/movie exports. The
only launch interface is the browser workbench.

`local-checks.log` records 73 passing Python tests and five frontend tests.
The scientific controls check mismatched parents, physical windows, units,
replica identifiers, withheld fractions, compressed reports, export provenance,
existing-file preservation and actual MP4/PNG/PDF/SVG rendering without Tk.

`browser.json` records a real Chromium walkthrough using explicitly synthetic
analysis controls; those fixtures are not scientific measurements.
`workbench-browser.json` records an actual 1500-step, 64-particle engine run,
saved playback, navigation, responsive layout and WebGL context-loss fallback.
`real-report.json` records the displayed existing copper confirmation values.
`verification.json` identifies the real report, screenshot and unchanged
historical trajectory/media source hashes. The screenshot reads the existing
Mishin B report; it adds no new parents or physical-convergence claim.

Reproduce core checks with `make build` and `make check`. The optional Chromium
scientific check runs with `python tests/run_browser_analysis.py`; configure
Playwright and Chromium as described in `docs/workbench.md`. Install the media
and plots extras to exercise all optional exporters. Raw walkthrough folders
are retained locally under `build/browser-analysis`.

`package.json` records a fresh wheel and source-archive check: 51 runtime
modules/assets and 154 source files matched their working copies. A clean
wheel-only installation with no Node executable and no Tk import completed
real lattice/copper/staged runs, saved analysis, and checkpoint continuation
from step 40 to 42 while preserving the input checkpoint. The full installed
source inventory and build logs remain in `build/browser-analysis/package`.
This validates the locally built distributions, not an external release.
