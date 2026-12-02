# Local validation of condition filters and elastic response

The headless execution discovers 31 tests, explicitly skipping six that
require a display. The separate real Tk execution passes those six tests.
Together they execute 31 distinct cases. The original logs remain here.
The displayed four-corner values and minimum-size window layout are checked
against the saved analysis; `docs/elastic-response.json` fingerprints the
actual screenshots, data, modules, tests and console logs.

`package.json` records a fresh source archive and wheel built from the
identified clean commit. Every GUI module is compared byte for byte with
the distributions and an isolated installation. The source archive also
includes current documentation, screenshots, experiment drivers and tests.
The installed scientific reader is checked against all twelve real
four-corner entries, and its filters against the new 120-record study.
The packaging check reuses the earlier passing tests only for identical
GUI module bytes. It does not start new simulations or publish a release.
