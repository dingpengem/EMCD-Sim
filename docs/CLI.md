# EMCD-Sim command-line tutorial

Use the headless command to replay one saved calculation, run a standalone
YAML input, or export a saved multisite calculation as portable input files.
The CLI is included in the repository's `main` branch. The Windows and macOS
beta.3 downloads on the homepage provide the desktop application.

## Install from `main` in a clean environment

Use Git and Python 3.11. The following commands create a new `emcd-tutorial/`
parent containing the checkout, environment and output folders. Keep that parent
as your working directory for **all** examples below. Choose another unused
parent name if it already exists.

**Bash — macOS or Linux**

```bash
mkdir emcd-tutorial
cd emcd-tutorial
git clone --branch main https://github.com/dingpengem/EMCD-Sim.git
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install ./EMCD-Sim
mkdir results
```

**Windows PowerShell**

```powershell
New-Item -ItemType Directory -Path emcd-tutorial -ErrorAction Stop
Set-Location emcd-tutorial
git clone --branch main https://github.com/dingpengem/EMCD-Sim.git
py -3.11 -m venv .venv
. .\.venv\Scripts\Activate.ps1
python -m pip install ./EMCD-Sim
New-Item -ItemType Directory -Path results -ErrorAction Stop
```

With the environment active, verify the commands and record the installed
checkout's revision:

```sh
emcd-sim run --help
emcd-sim export-input --help
git -C ./EMCD-Sim rev-parse HEAD
```

The headless installation needs neither Qt nor the desktop app. GitHub's source
ZIP can also be extracted and installed with `python -m pip install ./EMCD-Sim-main`,
but it does not include Git history. A source ZIP is not a desktop application.

### Update an existing installation

If you already have a clone, use `git worktree list` inside it to locate the
checkout marked `[main]`. From that checkout, pull the latest source and
reinstall it in your active CLI environment.

```sh
git pull --ff-only origin main
python -m pip install .
```

Return to the tutorial parent directory before using the paths below.

The examples below use paths relative to the **parent** of the checkout.

## Run the 20 nm bcc Fe example

The repository includes the [YAML input](../examples/cli/fe-017/input.yaml),
[bcc Fe structure](../examples/cli/fe-017/alpha_Fe_bcc_Im-3m.cif), and
[two-edge XMCD input](../examples/cli/fe-017/fe-017-two-edge.xmcd) together.
You do not need a saved project or a result archive.

```sh
emcd-sim run ./EMCD-Sim/examples/cli/fe-017/input.yaml --thickness-nm 20 --output ./results/fe-017-20nm
```

The case uses [017] at exact (200) Bragg excitation, 300 kV, and Bloch-wave
double channeling. The YAML resolves the CIF and XMCD paths relative to itself.
The XMCD fixture contains the two native edge samples and one sample that
preserves the source normalization. It is not a full spectrum and is not
intended for scans over other energies.

Read the signed A/B percentages from the saved spectrum:

```sh
python -c "import numpy as np; r=np.load('results/fe-017-20nm/virtual_detector_eels.npz'); print('\n'.join(f'{e:.3f} eV  {c:+.6f}%' for e,c in zip(r['bloch__energy_ev'],r['bloch__prb_relative_dichroism_percent'])))"
```

| Edge | Energy (eV) | Signed EMCD |
|---|---:|---:|
| L3 | 688.793 | +12.956991% |
| L2 | 701.166 | −19.390129% |

The signed percentage is `100 × (I_A − I_B) / (I_A + I_B)` at each selected
energy, using the recorded +M detector intensities. It is not an integrated
edge ratio. Use a new directory for each run. EMCD-Sim can reopen the saved
result from `results/fe-017-20nm/project.json`.

## Replay a saved calculation

The first command below replays the Fe calculation just created. For other
cases, supply an individual saved calculation's `project.json`. A collection's top-level `project.json`
lists the calculations. Use the manifest under `calculations/<id>/project.json`
or the manifest of a standalone saved result. A configuration without a
saved calculation cannot be replayed.

```sh
emcd-sim run ./results/fe-017-20nm/project.json --output ./results/fe-replayed
```

The command performs a fresh calculation on the recorded structure, source
declarations, detector geometry, solver settings, and energy samples. It
resolves relative sources against the saved project and rejects missing or
changed sources and retired processing. Keep the project folder and any
declared external inputs intact. The command never overwrites an output.

## Override thickness or mistilt

```sh
emcd-sim run ./EMCD-Sim/examples/cli/fe-017/input.yaml --thickness-nm 20 --mistilt-x-mrad -2.5 --mistilt-y-mrad 2.5 --output ./results/fe-017-offset
```

`--thickness-nm` accepts 0.1 to 1000 nm inclusive, the same range as the
desktop control. The effective thickness is saved in the result along with
the original value. Without an override the recorded thickness is used.

`--mistilt-x-mrad` and `--mistilt-y-mrad` are independent signed offsets
along the GUI tilt directions. An omitted component contributes zero. The
CLI resolves the reference tilt first, aligning to Bragg if requested, and
adds the offsets once. The saved settings contain the effective tilt, and
`replay_overrides.mistilt_mrad` records the reference, offsets, effective
tilt, and target excitation error `s_g` in inverse angstroms. Replaying the
output without overrides uses its already-effective tilt.

### Sweep thickness and transverse mistilt

This four-run example combines 20 and 40 nm with y offsets of 0 and +15 mrad,
all from the same Fe YAML. Choose a fresh parent directory when repeating it.

**Bash (macOS, Linux, or WSL)**

```bash
(
  set -e
  out=./results/fe-sweep
  mkdir "$out"
  for nm in 20 40; do
    for y in 0 15; do
      emcd-sim run ./EMCD-Sim/examples/cli/fe-017/input.yaml \
        --thickness-nm "$nm" --mistilt-y-mrad "$y" --output "$out/t${nm}_y${y}"
    done
  done
)
```

**Windows PowerShell**

```powershell
$out = New-Item -ItemType Directory -Path ./results/fe-sweep -ErrorAction Stop
foreach ($nm in 20, 40) {
    foreach ($y in 0, 15) {
        $dest = Join-Path $out.FullName "t${nm}_y${y}"
        emcd-sim run ./EMCD-Sim/examples/cli/fe-017/input.yaml --thickness-nm $nm --mistilt-y-mrad $y --output $dest
        if ($LASTEXITCODE -ne 0) { throw "Calculation failed at $nm nm, y = $y mrad" }
    }
}
```

## Write a YAML recipe

For a new standalone case, use the [Fe YAML](../examples/cli/fe-017/input.yaml)
as a template. `structure`, `geometry`, `xmcd`, and `detector` are the
required sections for a uniform XMCD calculation. The five-column format is
energy in eV, RP, LP, XMCD (RP minus LP), and XAS (RP plus LP). With a full
source spectrum, the native grid is available for spectrum calculations.
Declared magnetization, handedness, and edge energies specify an effective
axisymmetric tensor, not a full DFT MDFF. Detector centers are `[qx, qy]` in
A then B order. Reciprocal coordinates and cutoffs use cycles per angstrom.

A project-backed YAML recipe can instead use a saved calculation for the
structure, sources, detectors, and solver. Save the following as
`recipe.yaml` after replacing the `project` path with your own:

```yaml
project: path/to/calculation/project.json
geometry:
  thickness_nm: 33
  tilt_mrad: [0.0, 0.0]
  exact_bragg: true
```

The project path is relative to the recipe. All geometry fields are
optional. `exact_bragg` adjusts tilt x while keeping the reference y tilt
before adding any CLI mistilt.

```sh
emcd-sim run ./recipe.yaml --mistilt-x-mrad -2.5 --mistilt-y-mrad 15 --output ./results/recipe-offset
```

## Export a standalone multisite calculation

```sh
emcd-sim export-input path/to/calculation/project.json --output ./results/multisite-inputs
emcd-sim run ./results/multisite-inputs/input.yaml --thickness-nm 20 --output ./results/multisite-20nm
```

Replace `path/to/calculation/project.json` with an individual rerunnable
multisite calculation saved by the desktop app, such as a Fe(A)/Fe(B) Local
site-group run. The uniform Fe example above is a standalone XMCD calculation;
use a multisite result to exercise group-preserving export. Choose a new
folder. Copy the whole exported folder when moving the case. The export
includes `input.yaml`, a crystal file, and the distinct MDFF source files.
It keeps the CIF when it reproduces the saved structure and atom order,
otherwise it writes a numeric crystal snapshot. The original project and
its results are not inputs to the new calculation.

Site indices are zero-based in the complete crystal's order. Atoms not
assigned to a group contribute to elastic propagation only. Each group
keeps its own crystal-frame moment and MDFF binding, including physical
reversal. Groups may share an MDFF file without sharing that binding. The
export preserves the recorded tilt, energy samples, modeled windows,
apertures, and solver settings.
