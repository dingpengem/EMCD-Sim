# EMCD-Sim command-line tutorial

Use the headless command to replay one saved calculation, run a standalone
YAML input, or export a saved multisite calculation as portable input files.
The CLI is included in the repository's `main` branch. The Windows and macOS
beta.3 downloads on the homepage provide the desktop application.

## Install in a clean environment

Use Git and Python 3.11. Start in a new working directory and keep it as the
working directory for the tutorial. The commands below create `EMCD-Sim/`
and its sibling `.venv/`.

```sh
git clone --branch main https://github.com/dingpengem/EMCD-Sim.git
```

Create and activate the environment on macOS or Linux with Bash.

```bash
python3.11 -m venv .venv
source .venv/bin/activate
```

On Windows, use PowerShell and the Python launcher.

```powershell
py -3.11 -m venv .venv
. .\.venv\Scripts\Activate.ps1
```

With the environment active, install the CLI and check both commands.

```sh
python -m pip install ./EMCD-Sim
emcd-sim run --help
emcd-sim export-input --help
```

This install needs neither the desktop app nor Qt.

### Update an existing installation

If you already have a clone, use `git worktree list` inside it to locate the
checkout marked `[main]`. From that checkout, pull the latest source and
reinstall it in your active CLI environment.

```sh
git pull --ff-only origin main
python -m pip install .
```

The examples below use paths relative to the **parent** of the checkout.

## Run the 20 nm bcc Fe example

The repository includes the [YAML input](../examples/cli/fe-017/input.yaml),
[bcc Fe structure](../examples/cli/fe-017/alpha_Fe_bcc_Im-3m.cif), and
[two-edge XMCD input](../examples/cli/fe-017/fe-017-two-edge.xmcd) together.
You do not need a saved project or a result archive.

```sh
emcd-sim run ./EMCD-Sim/examples/cli/fe-017/input.yaml --thickness-nm 20 --output ./fe-017-20nm
```

The case uses [017] at exact (200) Bragg excitation, 300 kV, and Bloch-wave
double channeling. The YAML resolves the CIF and XMCD paths relative to itself.
The XMCD fixture contains the two native edge samples and one sample that
preserves the source normalization. It is not a full spectrum and is not
intended for scans over other energies.

Read the signed A/B percentages from the saved spectrum:

```sh
python -c "import numpy as np; r=np.load('fe-017-20nm/virtual_detector_eels.npz'); print('\n'.join(f'{e:.3f} eV  {c:+.6f}%' for e,c in zip(r['bloch__energy_ev'],r['bloch__prb_relative_dichroism_percent'])))"
```

| Edge | Energy (eV) | Signed EMCD |
|---|---:|---:|
| L3 | 688.793 | +12.956991% |
| L2 | 701.166 | −19.390129% |

The signed percentage is `100 × (I_A − I_B) / (I_A + I_B)` at each selected
energy, using the recorded +M detector intensities. It is not an integrated
edge ratio. Use a new directory for each run. EMCD-Sim can reopen the saved
result from `fe-017-20nm/project.json`.

## Replay a saved calculation

For this and the following sections, replace `path/to/calculation/project.json`
with a result you have already saved. A collection's top-level `project.json`
lists the calculations. Use the manifest under `calculations/<id>/project.json`
or the manifest of a standalone saved result. A configuration without a
saved calculation cannot be replayed.

```sh
emcd-sim run path/to/calculation/project.json --output ./replayed-run
```

The command performs a fresh calculation on the recorded structure, source
declarations, detector geometry, solver settings, and energy samples. It
resolves relative sources against the saved project and rejects missing or
changed sources and retired processing. Keep the project folder and any
declared external inputs intact. The command never overwrites an output.

## Override thickness or mistilt

```sh
emcd-sim run ./EMCD-Sim/examples/cli/fe-017/input.yaml --thickness-nm 20 --mistilt-y-mrad 2.5 --output ./fe-017-offset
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
  out=./fe-sweep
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
$out = New-Item -ItemType Directory -Path ./fe-sweep -ErrorAction Stop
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
emcd-sim run ./recipe.yaml --mistilt-x-mrad -2.5 --mistilt-y-mrad 15 --output ./recipe-offset
```

## Export a standalone multisite calculation

```sh
emcd-sim export-input path/to/calculation/project.json --output ./multisite-inputs
emcd-sim run ./multisite-inputs/input.yaml --thickness-nm 20 --output ./multisite-20nm
```

Pass an individual, rerunnable multisite calculation and choose a new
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
