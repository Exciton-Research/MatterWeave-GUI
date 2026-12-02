# Local GUI validation for the copper follow-up

The headless run discovers 26 tests, with five desktop tests skipped.
The separate real Tk run executes all five desktop tests. Together these
execute 26 distinct cases; the second run does not add five independent cases.

The tests cover saved measurements, physical-time windows, explicit-parent
pairing, invalid comparison rejection, numeric range handling, trajectory
reading, actual movie frame counts, run continuation and desktop controls.
The updated guidance names both comparison modes and accepts any recorded
study summary, including the complete copper archive.

The actual 544-case timestep example exposed clipped signed pressure ticks.
The real Tk regression fails on the preceding app with a label outside the
canvas; `axis-clipping-before.log` preserves that failure. The corrected
plot measures its tick labels and reserves enough left margin. The same
regression and all desktop checks pass after the fix, including at the
980-by-680 minimum window size.

The receipt records the exact tested module bytes and original log hashes.
Its base commit identifies the preceding tree; the module hashes identify
the tested worktree committed with this receipt. The headless checks use
Python 3.14 with NumPy; the real Tk checks use Python 3.10. Scope remains
the recorded local environments, with no remote-workflow or material-accuracy
claim.

The actual eight-parent pressure example and its CSV hashes remain in the
saved-run analysis guide. A later complete-study check separately validates
the published 544-case index and paired 1-fs/2-fs measurements.
