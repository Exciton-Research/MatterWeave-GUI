# Desktop model-fluid experiments

All 48 planned cases are retained; 0 failed final runs.

The four-panel figure reports actual measurements. Points in A and D are independent replicas.
The RDF shading is the range across three replicas, not a confidence interval.
Temperature means use steps at or after time 5; NVE runs share a warmed state within each replica.

| Timestep | Mean RMS energy displacement / particle |
| --- | ---: |
| 0.001 | 6.9904571e-06 |
| 0.002 | 2.8409371e-05 |
| 0.004 | 0.00011566187 |
| 0.008 | 0.00046378053 |

| Initial -> target T | Individual replica means after discard |
| --- | --- |
| 0.2->0.8 | 0.814711, 0.786955, 0.799293 |
| 0.2->1.6 | 1.636641, 1.622536, 1.623575 |
| 3.0->0.8 | 0.796598, 0.811388, 0.808356 |
| 3.0->1.6 | 1.600332, 1.590640, 1.588202 |

Exact same-environment continuation: 8/8 completed restart cases.
Both NVE and Langevin compare every archived array and metadata block byte for byte.

| Activation | Individual mean coordination values |
| --- | --- |
| 0.2 | 0.692739, 0.672027, 0.668129 |
| 0.3 | 0.525097, 0.483918, 0.498782 |
| 0.4 | 0.365497, 0.348684, 0.371832 |
| 1.0 | 0.086501, 0.076267, 0.081871 |

## Files and reproduction

`summary.json` retains all case metrics, input hashes and hashes of complete raw outputs.
`curves.csv` samples at most 501 measurement rows per case, retaining both endpoints.
Metrics use complete measurements; RDF/coordination use post-discard saved coordinates.
`environment.json` records the original collector, protocol and engine/desktop source hashes.
The collector/protocol commit predates collection. `report.json` records this report's versions and digests.

Four `.tar.gz` archives retain selected complete run directories, including input, full CSV,
coordinates, checkpoint and logs. Extract them here with `tar -xzf CASE.tar.gz`.
Then open this `summary.json` in the desktop's Experiments tab and open a selected case.
Other raw outputs remain in the local ignored collection directory; regenerate them with the fixed collector.

Each MP4 shows only actual saved frames at 12 display frames/s. Its JSON receipt lists every source step
and hashes the uncompressed trajectory found inside its run archive. Display radii are arbitrary.

A scratch-space quota interrupted seven structure runs in the first attempt. `recovery.json` records
the repeated cases and unchanged input hashes. Original partial outputs and the failure log remain
under `infrastructure-failure/` in the local collection. Recovery changed no physical settings or seeds.

Run `python experiments/report.py --data COLLECTION --out NEW_DIRECTORY` to reproduce this report.

## Interpretation limits

Short fixed-density model-fluid runs. No calibrated confidence coverage, equilibration guarantee, bulk extrapolation, material accuracy or performance comparison. Videos show actual saved particle centers at display fps, without interpolation. Record source and protocol hashes before collection.

These are classical simulation experiments, not laboratory measurements. The paper's free-energy
study has its own sampling evidence and independent-analysis limitations.
