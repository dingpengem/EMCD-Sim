# Physics-core source registration

The earlier readability registry matches Git revision `d3d3530`. The
read-only review composed both the unit and physics maps against that revision
and compared 680 paths using the existing UTF-8 BOM and CRLF canonicalization
or raw-binary mode. It found 213 different slots, including 51 paths no longer
present under their former names. Seven slots had already changed on
`b6bdb0c`, before the physics-core checkpoint. Their old identities belong
to the earlier review, not to the live checkout.

The additive current registration records the successor of each affected slot.
The classifications behind those entries are:

| Review area | Disposition |
|---|---|
| Main's acceptance and scheduling files | Inherited changes between the frozen readability revision and `b6bdb0c`. They include runtime diagnostics and scheduling changes. The earlier release identities remain archived. |
| Physics packages and script imports | Intentional relocations into the five domains. Reproducibility and validation callers use those owners. Explicit removed or merged slots cannot reappear. |
| Numerical kernels | The retained single-channeling, Bloch-wave double-channeling and FFT double-channeling function bodies match the earlier source apart from imports. Removed runners and independently evaluated references are test-only. Complete current kernel files also have their own reviewed pins from `b7b1973`. |
| GUI post-edge processing | Intentional retirement. The source, controls, output and exclusive tests were removed. Raw aperture-pair maps have their own test under the current filename. |
| CLI and test infrastructure | Intentional installed replay, override and export routes, tutorial input, and live test adapters. Frozen release docs and historical MDFF fixtures retain their original identities. |
| Windows spec and acceptance | The adaptive-factor provenance import moved to its elastic-propagation module. Acceptance imports are discoverable by PyInstaller through the launcher and desktop entry point. The CLI guide and three Fe inputs are copied only as documentation, correcting dangling links. The workflow also exposed an obsolete label import before PyInstaller. The builder and spec now read metadata directly from the headless provenance module. No solver coefficients, runtime DLL policy, or published release assets changed. |

The first cross-platform draft runs reached the 25-minute limit during the
full suite. The CI budget is now 120 minutes. The pytest command and collected
checks are unchanged.

The frozen Ni [111] desktop check also inherited a reference to the former
memory label. The live resource panel places numerical warnings on the estimate
tooltip and uses that label for worker information. Acceptance now checks the
actual disclaimer in the tooltip and records it separately from the worker
preview. The numerical warning and the scientific acceptance thresholds
remain unchanged.

The full Ubuntu job exposed inherited host assumptions in the resource
tests. The real Cr comparison now requests at most the process's available
workers, the memory-only test provides its own capacity, and the Windows
BLAS preflight test provides a Windows runtime fixture on every host.
Production allocation and the intensity tolerances are unchanged.

The macOS job stalled after Qt ignored the Retain Calculation message-box
title. The test-owned dialog fixture now matches the default Keep as New
Calculation action. Application Save and Replace behavior is unchanged.

The archive contains the previous bytes needed by the old review and offline
mutation checks. Its members come from the frozen Git revision. The active
identities come from the separate reviewed Git commit named in the new
registration, not the working tree. Neither the old registration records nor
their hashes were rewritten.
