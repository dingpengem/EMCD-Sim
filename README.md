# EMCD-Sim

Research software for electron magnetic circular dichroism (EMCD), core-loss EELS and dynamical electron diffraction in transmission electron microscopy. Developed by Ding Peng; distributed under the MIT License.

For calculations from a terminal, the [CLI tutorial](docs/CLI.md) covers installation from `main`, a bcc Fe example, and thickness and mistilt sweeps.

## Download — Research Beta

| Platform | Version and package | Installation | First calculation | Release notes |
| --- | --- | --- | --- | --- |
| Windows x64 | [v0.9.0-beta.3 Windows ZIP](https://github.com/dingpengem/EMCD-Sim/releases/download/v0.9.0-beta.3/EMCD-Sim-v0.9.0-beta.3-Windows.zip) | [Windows installation](docs/INSTALL_WINDOWS.md) | [Windows Quick Start](docs/QUICK_START.md) | [Windows beta.3](docs/RELEASE_NOTES_0_9_0_BETA_3.md) |
| macOS Apple Silicon | [v0.9.0-beta.3 macOS ARM64 ZIP](https://github.com/dingpengem/EMCD-Sim/releases/download/v0.9.0-beta.3-macos-arm64.1/EMCD-Sim-v0.9.0-beta.3-macos-arm64.zip) | [macOS installation](docs/INSTALL_MACOS.md) | [macOS Quick Start](docs/QUICK_START_MACOS.md) | [macOS beta.3 release](https://github.com/dingpengem/EMCD-Sim/releases/tag/v0.9.0-beta.3-macos-arm64.1) |

Download and **extract the complete folder**, then launch the EXE/app. For Windows, retain **_internal beside EMCD-Sim.exe**; the EXE alone is not self-contained. Packaged use requires neither Python nor Conda, nor manual BLAS environment variables. Windows requires the documented external Microsoft x64 VC++ v14 runtime. The macOS app is ad-hoc signed, not notarized; follow its first-launch guide.

Windows and macOS packages have **different source revisions**. Each package's build information and matching corresponding-source asset identify its exact source. [Earlier releases](https://github.com/dingpengem/EMCD-Sim/releases), including Windows beta.1 and [macOS beta.1](https://github.com/dingpengem/EMCD-Sim/releases/tag/v0.9.0-beta.1-macos-arm64.1), remain available unchanged.

Published Windows beta.3 source: `f2965cbfbddb0b839c5eb4db8e1b50d2047fa4a6`; published macOS ARM64 beta.3 source: `05eb7b372003f177e03e65846e720260b7d3ad9c`. The prior Windows beta.2 source remains `18f63bfe20c24be128c53c5f55ef3cfdf7f6b246`. This homepage's post-publication update does not change the tagged packages. The macOS beta.3 package includes the Phase 3 refactor from the Windows baseline and focused macOS packaging, resource and Viewer-focus corrections.

## macOS ARM64 beta.3 Update

The macOS Research Beta now packages the Phase 3 headless, material-independent engine with BW/MS Single/Double Channeling and explicit Global/Local magnetic configuration. Valid MDFF **Done** stages the draft and returns focus to the existing 3D Viewer; complete Material acceptance still requires **Apply and Close**. MDFF Cancel retains its rollback behavior and returns focus to that Viewer.

The user passed manual GUI acceptance of this exact candidate, including real mouse interaction with MDFF Done. Focused verification recorded **8 native Cocoa tests**, **30 affected offscreen tests passed / 1 optional fixture skipped**, and **42 packaged lifecycle checks**, plus packaged Ni calculations, Save/Open and exports. All 231 bundled Mach-O files support ARM64. Earlier RC4 numerical/memory checks retain their own provenance; they were not rerun or relabeled as RC5 results. This is ad-hoc signed, without Developer ID or notarization; clean-machine/quarantined-download installation remains untested. See the [macOS beta.3 release](https://github.com/dingpengem/EMCD-Sim/releases/tag/v0.9.0-beta.3-macos-arm64.1) and [public acceptance and source provenance](docs/MACOS_BETA3_PUBLIC_RELEASE.md).

## Windows Phase 3 Update and Validation

Windows beta.3 packages the canonical headless, material-independent forward engine with explicit structure, material/provider and geometry inputs. It preserves BW/FFT multislice Single/Double Channeling, explicit multisite magnetic configurations and MDFF preparation, centralized CPU/memory management, historical Ni presets and saved-project compatibility. This refactor changes scientific ownership and maintenance; it adds no new physical model.

The recorded complete regression at `a97ccf14e890b9e52fc57d47261117717825f5ba` passed **1,762 tests with 62 existing skips and zero failures/errors** (1,824 collected). Independent original-source comparison passed **22 cases / 2,294 exact arrays**. The final Windows EXE passed **19 projects / 57 NPZ files / 1,763 exact arrays**, all **11 native QA profiles**, and **manual GUI acceptance**. All five public assets were downloaded and checksum-verified. These results retain their recorded source identities; the complete regression was not rerun for release bookkeeping. Clean-PC/VM validation is not claimed.

See the [beta.3 release and downloads](https://github.com/dingpengem/EMCD-Sim/releases/tag/v0.9.0-beta.3), [release notes](docs/RELEASE_NOTES_0_9_0_BETA_3.md), [release acceptance and source provenance](docs/PHASE3_WINDOWS_PUBLIC_RELEASE.md), and [complete regression/integration report](docs/PHASE3_FINAL_REGRESSION_AND_MAIN_INTEGRATION.md).

## Capabilities

For source development, see the [current physics/code map](docs/PHYSICS_CODE_MAP.md)
and [responsibility/name review](docs/REFACTOR_NAME_MAP.md). They distinguish
implemented physics, shared numerical methods, material presets and compatibility
interfaces; this refactor adds no scientific capabilities.

| Area | Implemented scope |
| --- | --- |
| Structure | ASE/CIF import, interactive 3D viewer, crystallographic group suggestions with original atom indices/Wyckoff provenance, manual magnetic subgroups. Ordinary CIFs infer neither magnetic order nor MDFF. |
| Elastic scattering | Neutral-atom Adaptive Dirac–Padé Z=1–118; historical Ni Lobato compatibility; explicit finite diffraction support and geometry. |
| Inelastic response | Independent element/site-group XMCD-constrained, synthetic Atomic Ionization and Manual tensor providers; validated magnetic reversal pairs; independent modeled energy windows. |
| Propagation | Bloch-wave (BW) and FFT Multislice (MS), Single and Double Channeling. Elastic paths within a localized event remain coherent; independent ionization events sum incoherently. |
| Results | Shared Global/Local Total, Element, Group Mean, additive Group Contribution and comparison views; spectra, selected angular maps, CSV/NPZ and PNG/SVG exports. |
| Projects and resources | Multiple calculations, Save/Open and two-run comparison; hardware-aware Auto/Manual workers and memory admission, bounded tasks and automatic BLAS safeguards. |

## Next-Gen A: Design and Measured Groundwork

Next-Gen A established an audited design and bounded performance foundation:

- [Architecture readiness](docs/NEXTGEN_A_ARCHITECTURE_READINESS.md)
- [Depth and STEM physics design](docs/NEXTGEN_A_DEPTH_STEM_PHYSICS_DESIGN.md)
- [Measured performance baseline](docs/NEXTGEN_A_PERFORMANCE_BASELINE.md)
- [Implementation roadmap](docs/NEXTGEN_A_IMPLEMENTATION_ROADMAP.md)

Depth-localized scattering, convergent probes, scanned STEM-EMCD and GPU/HPC execution are **future work**, not implemented beta.3 features. The proposed engine/models/physics/providers directory migration remains deferred.

## Historical Performance Benchmarks

These previously recorded development measurements are preserved for their original version, hardware and measurement context. They are not new beta.3 release benchmarks or evidence of a beta.3 speed or memory-efficiency improvement.

Existing completed **one-worker calculation wall times**, excluding launch, rendering, saving and export:

| Backend | Windows (s) | macOS (s) |
| --- | ---: | ---: |
| BW Single | 1.724 | 1.365 |
| BW Double | 25.131 | 14.970 |
| MS Single | 1.580 | 1.279 |
| MS Double | 252.754 | 135.037 |

![Matched one-worker calculation times; logarithmic seconds axis](docs/images/v090b2/windows-macos-calculation-times.png)

Windows: Intel Core i7-1365U, Windows 11 x64, 32 GiB, NumPy/SciPy OpenBLAS. macOS: Apple M2 Pro (6P+4E), 16 GiB, Accelerate. Matched inputs: FCC Ni **3.520 Å**, 200 kV, 10 nm, [017]/(200), full finite ZOLZ/21 beams, identical XMCD declarations, **243 energies**, two **97×97** maps, 64 depth nodes/subpixels, matched Thales detectors and MS FFT/depth schedule. These use recorded development sources, not a new timing claim for every package.

| Double Channeling | Windows 1 / 2 / 4 workers (s) | macOS 1 / 2 / 4 workers (s) |
| --- | --- | --- |
| BW | 25.131 / 24.916 / 34.095 | 14.970 / 14.576 / 20.775 |
| MS | 252.754 / 136.062 / 140.395 | 135.037 / 92.910 / 78.065 |

More workers are not always faster: BW Double scaled weakly; MS Double benefited more. Auto is resource-aware, not a measured optimum. Equal-worker timings and Auto allocations are separate comparisons.

Estimated **working arrays**, estimated **process peak**, measured process **RSS**, incremental calculation RSS and the **memory budget** differ. SC working arrays were smaller than DC here; application baseline, residency and allocators can reverse total-RSS ordering. A budget is not consumption.

See the [Windows report and matched comparison](docs/WINDOWS_SC_DC_RESOURCE_BENCHMARK.md), [pinned macOS report](https://github.com/dingpengem/EMCD-Sim/blob/6475afed8d133fe39773c08701b216312cd455d5/docs/MACOS_SC_DC_RESOURCE_BENCHMARK.md), and [per-array numerical evidence](docs/WINDOWS_MACOS_NUMERICAL_EQUIVALENCE.md). Hardware, BLAS and OS accounting differ; thermal/statistical repeatability is limited. The obsolete 93.4 s Mac timing was controller overhead; corrected BW Single is **1.365 s**, without a kernel change. BW Single direct numerical comparison passed; direct BW Double/MS Single/MS Double raw-array comparisons remain **INCOMPLETE**. Timing is not numerical equivalence, convergence or calibration.

## Quick Start and Documentation

**Import CIF → set Material M → configure MDFF → geometry/sampling/resources → Run → Results → Save/Open → export.**

1. **Material → Open CIF… → 3D Structure Viewer… → Site groups**. Inspect original indices; create magnetic subgroups explicitly when structural equivalence does not imply magnetic equivalence.
2. Select **Global Magnetization Mode** or **Local Site Magnetization Mode**. Material owns M; Local mode locks Global M. Exclude non-ionizing groups without deleting their atoms from the elastic structure.
3. **Configure MDFF…** in the explicit Global/group context. Validate source, conventions, frames and coverage; finish **Done → Apply and Close**. Cancel discards drafts; failed Apply preserves accepted settings. Preview alone does not accept a provider.
4. Configure geometry, propagation, energy/map sampling, detectors and **Compute Resources**. Auto never silently reduces scientific sampling. **Run EMCD / EELS**, inspect spectra/maps, save the full project folder and export from Results.

The [Windows Quick Start](docs/QUICK_START.md) covers the packaged, verified 243-energy/97×97 Ni example. [Complete Tutorial](docs/TUTORIAL.md) includes Local groups and exclusions. Also see [macOS Quick Start](docs/QUICK_START_MACOS.md), [User Guide](docs/USER_GUIDE.md), [MDFF workflows](docs/MDFF_WORKFLOWS.md) and [documentation index](docs/INDEX.md).

### Command-line quick start

From the root of a `main` checkout, use an activated Python 3.11 environment to install the headless CLI and run Fe [017] at 20 nm.

```sh
python -m pip install .
emcd-sim run examples/cli/fe-017/input.yaml --thickness-nm 20 --output fe-017-20nm
```

The run writes a GUI-readable `fe-017-20nm/project.json`. Choose a fresh output directory for each run. See the [CLI tutorial](docs/CLI.md) for the expected Fe L₃/L₂ signals and for exporting a saved multisite calculation to portable YAML.

## Scientific References

EMCD-Sim implements and integrates established scattering methods; it does not claim to originate Bloch waves, multislice, MDFF or EMCD. Key sources include [Rusz, Rubino & Schattschneider (2007)](https://doi.org/10.1103/PhysRevB.75.214425), [Negi, Idrobo & Rusz (2018)](https://doi.org/10.1038/s41598-018-22234-8), [Dwyer (2005)](https://doi.org/10.1016/j.ultramic.2005.03.005), [Lobato & Van Dyck (2014)](https://doi.org/10.1107/S205327331401643X), and the [Adaptive Dirac–Padé preprint](https://arxiv.org/abs/2608.14934v1).

The [scientific bibliography and implementation map](docs/SCIENTIFIC_REFERENCES.md) distinguishes foundations, consulted background, alternative methods, historical providers and third-party data, including access limits and approximations. A paper describing a theory does not validate this implementation.

## Citation and Attribution

**If you use EMCD-Sim in your research, please cite the original software in any resulting publications, presentations, or technical reports.**

Peng, D. (2026). *EMCD-Sim: Electron Magnetic Circular Dichroism Simulation Software* (version used). https://github.com/dingpengem/EMCD-Sim. Report the version or exact source commit; Windows and macOS packages are not the same source revision.

This citation request extends to software derived from EMCD-Sim, including forks, modifications, adaptations, ports, source-based reimplementations, and AI-assisted derivative implementations. Using AI coding tools to rewrite, translate, adapt, or regenerate code derived from EMCD-Sim does not eliminate applicable original copyright and license notice obligations. This includes source-based work with ChatGPT, OpenAI Codex, GitHub Copilot, Claude or other assistants; [citation guidance](docs/CITATION.md) gives examples.

Academic citation is strongly requested, **not an added MIT license condition**. Independently developed software is not legally required to cite EMCD-Sim merely for implementing similar published physics, and resemblance alone does not establish that AI-generated code is derivative.

**Citing the scientific theories and methods underlying EMCD-Sim does not replace citing EMCD-Sim software when it is used. Citing EMCD-Sim does not replace appropriate citation of the original scientific literature.** [CITATION.cff](CITATION.cff), [BibTeX](CITATION.bib) and [detailed guidance](docs/CITATION.md) provide the software citation; the bibliography covers the science.

## Scientific Limitations

Research Beta, not calibrated quantitative spectroscopy. Finite ZOLZ, finite beam/FFT/depth support and continuous-depth localized ionization limit the model. General convergence is unestablished. The Ni 2.0 Å⁻¹ potential cutoff omits the first off-row harmonic near 2.029 Å⁻¹. Synthetic/effective MDFF do not establish absolute cross sections, calibrated Fe₃O₄/NiFe₂O₄ spectra or magnetic moments. Reversal-odd intensity and conventional detector A−B are distinct signals. Unsupported source-frame changes remain rejected; general tensor rotation and magCIF remain future work.

Historical failed/incomplete regression and source-guard records remain unchanged; focused release checks are not a new full regression. Independent clean-PC/VM validation and code signing are not claimed. [Release notes](docs/RELEASE_NOTES_0_9_0_BETA_3.md) state the evidence and limits.

## License

[MIT](LICENSE), unchanged. Retain applicable copyright and permission notices in copies or substantial portions. Third-party dependencies and data retain their own licenses, notices and corresponding-source requirements. See package notices and the [Windows installation guide](docs/INSTALL_WINDOWS.md).
