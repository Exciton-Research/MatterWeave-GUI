# React workbench validation

This record covers the React/Next.js/TypeScript conversion, Chart.js
measurements, typed run state and the Python-served static export. Source and
asset hashes identify the tested code; `frontend-manifest.json` separately
binds the compiled bundle to its TypeScript sources and pinned dependencies.
Earlier `validation/workbench/` records retain their original source revision.

The Python 3.10 run executes all 47 tests on a dedicated real Tk display.
Python 3.14 passes the available 40 tests with seven explicit Tk skips.
The default arrays-only environment passes 39 tests with the same seven Tk
skips and one optional media-export skip; its `make check` log is separate.
Two frontend regressions cover stale run responses and valid step bounds.
The browser uses a real 1500-step engine run, playback, seeking, analysis,
dialogs and 1600-pixel/390-pixel layouts. It checks actual colored particle
pixels, deliberately loses a WebGL context and verifies Canvas recovery.
Saved 2048-atom copper and new 864-atom precision configurations retain their
recorded physical times. All 222 historical comparison rows remain present;
the gzip precision report supplies 132 diagnostics and five full interactions.

Browser scratch is kept on the workspace filesystem. Earlier local attempts
exposed the separate temporary filesystem's quota and a file-browser loading
race; failed attempts and their outputs remain under the ignored build tree.
The passing run retains the original simulation and statistical assertions
and adds visible-pixel checks. Screenshots use the actual viewport.

`package.json` records the separately verified wheel and source archive:
all Python modules and recursive static assets match their source bytes;
the source archive includes TypeScript, lockfile, Makefile, docs and tests.
An isolated installed package, without Node or Tk imports, runs 40 actual
array-backend steps, reads five frames and 41 scalar rows, analyzes a recorded
interval, and resumes its unchanged checkpoint to step 42. These checks do
not publish a release, add independent material-study parents or establish
equilibrium sampling.
