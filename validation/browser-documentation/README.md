# Current browser documentation captures

The GUI README and linked guides now use current browser screenshots. The
engine README/workbench guide use byte-identical copies of the new copper,
curvature, GIF and MP4 assets. The old Tk images are not embedded in current
READMEs or guides. Original scientific records remain unchanged. The audit
checks image references in both READMEs and all their Markdown guides.

The capture opens a real loopback server and records Chromium without mocked
responses. It runs the real 64-particle model-fluid input for 1,500 steps,
checks 151 coordinate frames, plays recorded frames, opens the builder and
loads the retained copper curvature report. Eleven screenshots additionally
cover precision-study copper playback, the 544-case summary filtered to 56
cases, second Piola states, the earlier single-increment response, two real
eight-parent paired comparisons, thermal diagnostics and stage editing.

`capture.json` records source hashes, view selections and paired estimates.
`verification.json` records publication hashes, MP4/GIF checks and the audit
of embedded images. Chromium played the published H.264 MP4 and sought to
second 20 without a decode error. A fresh source archive contains byte-exact
copies of all new screenshots/media and capture scripts. The screen recording has no scientific-time pacing claim.
It is separate from the existing scientific coordinate movies.

To reproduce the raw screenshots and screen recording from this checkout,
with the sibling engine and retained scientific data present:

```sh
python experiments/capture_browser_docs.py --out build/new-browser-capture
```

Install Playwright, its Chromium and FFmpeg components in a development
environment. `PLAYWRIGHT_MODULE`, `CHROMIUM_EXECUTABLE` and
`CHROMIUM_ARGS_JSON` support existing separate installations. The command
creates a new output folder and preserves all existing results.

The published H.264 MP4 trims the first second of the raw WebM recording and
uses yuv420p, CRF 22 and fast-start metadata. The GIF previews 20 seconds
starting at MP4 second 2, at 3 fps and 768 pixels wide. The verification record
retains the raw recording hash and published media hashes. The full original
capture and new simulation output remain under
`build/docs-browser-refresh/capture-4` locally. No copper simulations were rerun.
