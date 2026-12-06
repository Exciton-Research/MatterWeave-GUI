# System-builder validation

The builder adds lattice generation, text-structure uploads, coordinate imports,
complete JSON editing, initial-coordinate previews, exclusive new-input saves
and a handoff to the existing simulation workspace. It does not add a force
model or new material-study observations. The existing trajectory reader,
workspace runner and scientific media renderer retain their original bytes.

Local checks:

```sh
make check
make build
```

The final check runs 55 Python tests: 47 pass and eight optional tests skip
(seven require a Tk display and one requires the optional media environment).
Both frontend regression tests and strict TypeScript checks pass. The eight
builder tests include actual NVE, NVT and NPT simulations and an imported
XYZ structure through the public CLI. Each completes 20 steps with five
recorded frames. Analytic checks verify SC/BCC/FCC counts, unique coordinates,
cell bounds, zero total momentum, the default engine's `2K/(3N)` temperature,
and deterministic seeds. The initial reported engine temperature equals the
requested 0.8 for each generated ensemble.

The API tests also check advanced types, charges and staged protocols;
relative structure paths; repeated saves and uploads; invalid parameters;
duplicate JSON fields; oversized inputs; workspace traversal and symlinks;
missing request tokens; and rejected external browser origins. Large drafts
exercise requests beyond the older 64 KiB API limit. Input validation leaves
no temporary input files behind.

`browser.json` records the real Chromium workflow from
`tests/browser_builder.mjs`. It generates 108 particles, verifies visible
particle pixels, deliberately loses a WebGL context and verifies Canvas
recovery with visible particles. It edits types/charges, runs 30 NVT steps,
checks four recorded frames, saves a modified copy, verifies that the original
input is unchanged, rejects invalid inputs and overwrite attempts, uploads and
imports two XYZ particles, and checks a 390-pixel layout. No page errors occur.
The documentation screenshot comes from this passing run.

`package.json` records a fresh wheel and source archive with 41 module/assets
and 61 source files checked against their original bytes. An isolated
installation without Node or Tk imports uses the builder to save and run a
108-particle system for 12 steps with four recorded frames. It also repeats
the existing 40-step model-fluid run and checkpoint continuation to step 42
without changing the original checkpoint. No external release is published.
`verification.json` binds the final runtime, frontend manifest and test drivers
to their hashes and records the local test counts.

The existing `tests/browser_workbench.mjs` also runs against the new bundle:
1500 actual model-fluid steps, seeking, playback, analysis, delayed-response
handling, navigation, dialogs, narrow layout and WebGL-to-Canvas recovery.
Its receipt is `workbench-regression.json`. Scientific copper archives and
their published comparison bounds are unchanged; that separate evidence
remains in the earlier React migration record.

To reproduce the browser checks, start the bundled workbench on a fresh
scratch workspace and pass its loopback address to each driver. Playwright
is a local validation dependency, not an installed GUI requirement. Set
`PLAYWRIGHT_MODULE` and `CHROMIUM_EXECUTABLE` when using an existing installation,
and `WORKBENCH_SCREENSHOTS` to retain receipts and screenshots. Keep browser
scratch on a filesystem with enough temporary space.

These are software and initialization checks. They do not establish stability
for arbitrary inputs, equilibrium sampling, real-material calibration, or
usability with first-time researchers. See the
[builder guide](../../docs/system-builder.md) for scope and units.
