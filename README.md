# EMCD-Sim

EMCD-Sim is research software for **dynamical electron diffraction, core-loss electron energy-loss spectroscopy (EELS), and electron magnetic circular dichroism (EMCD)** in transmission electron microscopy. Import a crystal, declare its magnetic sites and spectroscopy, calculate the electron propagation, and inspect virtual-detector spectra or momentum-space maps.

## Download — Research Beta

These are the currently published desktop applications. Download the application ZIP for your platform; Python and Conda are not needed for packaged use.

| Platform | Application ZIP | Embedded source | Installation |
| --- | --- | --- | --- |
| Windows x64 | [EMCD-Sim-v0.9.0-beta.3-Windows.zip](https://github.com/dingpengem/EMCD-Sim/releases/download/v0.9.0-beta.3-main-11aa9ff/EMCD-Sim-v0.9.0-beta.3-Windows.zip) | [`11aa9ff`](https://github.com/dingpengem/EMCD-Sim/commit/11aa9ff66ee31e223056eeac1131f3b215fb8ae0) | [Windows guide](docs/INSTALL_WINDOWS.md) |
| macOS Apple Silicon | [EMCD-Sim-v0.9.0-beta.3-macos-arm64.zip](https://github.com/dingpengem/EMCD-Sim/releases/download/v0.9.0-beta.3-macos-arm64.1/EMCD-Sim-v0.9.0-beta.3-macos-arm64.zip) | [`05eb7b3`](https://github.com/dingpengem/EMCD-Sim/commit/05eb7b372003f177e03e65846e720260b7d3ad9c) | [macOS guide](docs/INSTALL_MACOS.md) |

**Extract the complete ZIP.** On Windows, keep `_internal` beside `EMCD-Sim.exe`; the EXE alone is incomplete. Windows needs the Microsoft x64 VC++ v14 runtime described in its guide. The Mac app requires Apple Silicon and macOS 15+, and is **ad-hoc signed, not Developer ID signed or notarized**. Read the platform guide before first launch.

The desktop packages retain the source revisions above. The merged refactor and headless CLI are available from `main`; use the [command-line quick start](#command-line-quick-start) below. [Latest `main` source ZIP](https://github.com/dingpengem/EMCD-Sim/archive/refs/heads/main.zip) is source code, not a desktop application. [All releases and corresponding sources](https://github.com/dingpengem/EMCD-Sim/releases) remain available.

## Desktop quick start

1. **Open a structure:** choose **Material → Open CIF…** and inspect the cell and original atom indices in the **3D Structure Viewer**.
2. **Declare magnetic sites:** use Global Material magnetization or explicit Local site groups. Crystallographic equivalence does not determine magnetic order. Excluded ionizing groups still contribute atoms to elastic propagation.
3. **Configure MDFF:** choose the active Global/group context, supply the spectroscopy or tensor source, and confirm its element, edge, frame, reversal, and energy coverage. Finish **Done → Apply and Close**; preview alone does not accept the configuration.
4. **Set diffraction and sampling:** choose voltage, thickness, zone/target, tilt, beam/potential support, propagation, channeling, energy samples, apertures, and angular maps. Review **Compute Resources** before running.
5. **Calculate and inspect:** select **Run EMCD / EELS**. View detector EELS/EMCD spectra, magnetic/nonmagnetic components, or selected-energy angular maps. Save the complete project folder; export numerical data and figures from Results.

Start with the documented Ni example: [Windows quick start](docs/QUICK_START.md) or [macOS quick start](docs/QUICK_START_MACOS.md). It uses 243 spectral energies and two 97×97 maps. These are illustrative settings, not a convergence or calibration certificate.

## Command-line quick start

Use **Git and Python 3.11**. The headless installation needs no Qt or desktop app. In a new parent directory, these Bash commands install from `main` and run the tracked **bcc Fe [017], 300 kV, 20 nm** example:

```bash
mkdir emcd-tutorial
cd emcd-tutorial
git clone --branch main https://github.com/dingpengem/EMCD-Sim.git
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install ./EMCD-Sim
mkdir results
emcd-sim run ./EMCD-Sim/examples/cli/fe-017/input.yaml \
  --thickness-nm 20 --output ./results/fe-017-20nm
```

Keep `emcd-tutorial/` as the working directory. Each output directory must be new. The bundled CIF and XMCD inputs resolve relative to the YAML file. The saved `results/fe-017-20nm/project.json` can be reopened in EMCD-Sim.

At the two recorded edges, the signed detector asymmetry `100 × (I_A − I_B) / (I_A + I_B)` is **L₃ +12.956991%** and **L₂ −19.390129%**. These are point samples of the supplied effective XMCD model, not an integrated edge ratio or calibrated magnetic moment.

The [CLI tutorial](docs/CLI.md) includes Windows PowerShell installation, reading the saved values, standalone YAML, saved-calculation replay, portable multisite export, and independent thickness/x/y mistilt overrides.

## Simulation capabilities

| Area | Implemented scope |
| --- | --- |
| Crystal and diffraction geometry | ASE/CIF import, 3D structure inspection, original atom indices, zone/target orientation, Bragg alignment and mistilt, finite ZOLZ support. Neutral-atom Adaptive Dirac–Padé scattering and named historical Ni Lobato compatibility. |
| Magnetic sites | Global magnetization and explicit Local magnetic groups, per-group providers and modeled energy windows, selected-atom normalization, exclusions, and simultaneous reversal. Ordinary CIF import supplies neither magnetic order nor MDFF. |
| Propagation | Bloch-wave and FFT multislice. Single Channeling includes incoming diffraction; Double Channeling also includes post-loss outgoing diffraction. Elastic paths within a localized event remain coherent; independent ionization events sum incoherently. |
| Spectroscopy / MDFF | XMCD-constrained effective tensors, approximate Atomic Ionization, manual constant or energy-dependent tensors, and imported declared tensor pairs. Source identity, frames, conventions, positivity and coverage are validated. |
| Measurement and output | Fractional virtual apertures, EELS/EMCD spectra, selected-energy angular maps, Total/Element/Group views, group means and additive contributions, CSV/NPZ and PNG/SVG exports. |
| Reproducible workflows | Saved-project history and comparisons; headless YAML/replay/portable export; hardware-aware Auto/Manual workers and memory admission. Auto does not silently reduce scientific sampling. |

**Scientific scope:** Research Beta, not calibrated quantitative spectroscopy. The model has finite ZOLZ, beam, FFT, depth, energy and detector support; general convergence is unestablished. Effective/synthetic MDFFs do not validate absolute cross sections, calibrated material spectra or magnetic moments. Reversal-odd intensity and detector A−B are different observables. The Ni quick start's 2.0 Å⁻¹ potential cutoff omits the first off-row harmonic near 2.029 Å⁻¹. Scanned STEM-EMCD, GPU execution, complete atomic-3D/HOLZ/TDS/absorption models and general magCIF/tensor-frame support are not established features. See [physics and numerical methods](docs/PHYSICS.md) and [scientific references](docs/SCIENTIFIC_REFERENCES.md).

## Documentation and examples

- [Documentation index](docs/INDEX.md), [complete tutorial](docs/TUTORIAL.md), and [user guide](docs/USER_GUIDE.md).
- [MDFF workflows](docs/MDFF_WORKFLOWS.md) and the tracked [Fe CLI input and bundled sources](examples/cli/fe-017/).
- [Current physics/code map](docs/PHYSICS_CODE_MAP.md) and [refactor/name map](docs/REFACTOR_NAME_MAP.md).
- Historical evidence: [Windows beta.3 verification](docs/PHASE3_WINDOWS_PUBLIC_RELEASE.md), [macOS beta.3 verification](docs/MACOS_BETA3_PUBLIC_RELEASE.md), [regression/integration report](docs/PHASE3_FINAL_REGRESSION_AND_MAIN_INTEGRATION.md), and [Windows/macOS numerical evidence](docs/WINDOWS_MACOS_NUMERICAL_EQUIVALENCE.md).
- Historical performance and development plans: [resource benchmark](docs/WINDOWS_SC_DC_RESOURCE_BENCHMARK.md), [Next-Gen A measured baseline](docs/NEXTGEN_A_PERFORMANCE_BASELINE.md), and [roadmap](docs/NEXTGEN_A_IMPLEMENTATION_ROADMAP.md). Each report retains its original commit, hardware and limits; it is not a current-package performance claim.

## Citation and license

Developed by Ding Peng. If you use EMCD-Sim, please cite **Peng, D. (2026). *EMCD-Sim: Electron Magnetic Circular Dichroism Simulation Software*** and report the version and exact source commit used. [CITATION.cff](CITATION.cff), [BibTeX](CITATION.bib), and [citation guidance](docs/CITATION.md) provide the software citation. Cite the relevant scientific methods separately; citing their papers does not replace the software citation.

Scientific foundations include [Rusz, Rubino & Schattschneider (2007)](https://doi.org/10.1103/PhysRevB.75.214425), [Negi, Idrobo & Rusz (2018)](https://doi.org/10.1038/s41598-018-22234-8), [Dwyer (2005)](https://doi.org/10.1016/j.ultramic.2005.03.005), [Lobato & Van Dyck (2014)](https://doi.org/10.1107/S205327331401643X), and the [Adaptive Dirac–Padé preprint](https://arxiv.org/abs/2608.14934v1). The [bibliography and implementation map](docs/SCIENTIFIC_REFERENCES.md) explain their roles and the implementation's limits.

[MIT License](LICENSE). Academic citation is requested, not an extra MIT license condition. Retain applicable copyright and permission notices. Dependencies and data keep their own licenses; binary releases include notices and matching corresponding-source/replacement materials.
