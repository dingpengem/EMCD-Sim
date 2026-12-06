# Replay a saved calculation without the GUI

Install the wheel, then run:

```powershell
emcd-sim run "C:\Projects\My EMCD\calculations\<id>\project.json" --output "C:\Projects\Replayed run"
```

Use an individual calculation's manifest. A collection's top-level
project.json lists the retained calculations. Choose a calculation ID under
calculations, or use the project.json of a standalone saved result. An
inputs-only project cannot be replayed until a calculation has been saved.

The command loads the checksummed project and performs a fresh calculation
using its recorded structure, provider inputs, solver settings, detector
geometry, and energy samples. Relative input paths are interpreted against the
saved project, not the terminal's current directory. Keep any declared external
files at their recorded locations and preserve the files alongside the manifest.
The command rejects unavailable or changed sources and retired processing.

Choose a new output directory. The original project and any existing output
are left unchanged. Open the resulting folder in EMCD-Sim to view the new
spectra and any angular maps requested in the original calculation. Qt is not
needed to run the command.

Use `--thickness-nm` to change only the specimen thickness for this replay.
The range is 0.1 to 1000 nm inclusive, the same as the desktop control.
The result's settings use the effective thickness, and its metadata records
both the saved and effective values. Leave the option out to replay the
recorded thickness unchanged.

```powershell
emcd-sim run "C:\Projects\My EMCD\calculations\<id>\project.json" --thickness-nm 20 --output "C:\Projects\Replayed 20 nm"
```

## Mistilt from the resolved tilt

`--mistilt-x-mrad` and `--mistilt-y-mrad` add signed offsets in the same
directions as the GUI tilt controls. Each omitted component is zero.
Use either flag on its own or combine both with `--thickness-nm`.
For a saved calculation, the reference is its stored tilt. The offsets
are applied once, and there is no alignment after the offsets.

The result saves the effective tilt in its settings. Under
`replay_overrides.mistilt_mrad`, the metadata records the reference
tilt, requested offsets, effective tilt, and target excitation error
`s_g` in inverse angstrom. Plain replay of that result uses its effective
tilt directly.

## YAML replay recipes

A `.yaml` or `.yml` input references a saved calculation and can set
its reference geometry. The project path is relative to the YAML file.
The saved calculation still provides the structure, source declarations,
detectors, and numerical settings.

```yaml
project: saved/project.json
geometry:
  thickness_nm: 33
  tilt_mrad: [0.0, 0.0]
  exact_bragg: true
```

The geometry fields are optional. With `exact_bragg: true`, the
production Bragg routine adjusts x while keeping the reference y tilt.
The CLI adds any supplied offsets after doing this alignment.

```powershell
emcd-sim run .\ni.yaml --thickness-nm 33 --mistilt-x-mrad -2.5 --mistilt-y-mrad 15 --output .\ni-offset
```

## Standalone YAML with a CIF and an XMCD spectrum

Use `structure`, `geometry`, `xmcd`, and `detector` instead of
`project` to calculate without a saved project. Both file paths are
relative to the YAML file. The five-column WIEN2k XMCD input supplies
the native energy grid. The declared axis, handedness and edge samples
select the uniform ferromagnetic effective tensor, not a full DFT MDFF.

```yaml
structure: alpha_Fe_bcc_Im-3m.cif
geometry:
  zone: [0, 1, 7]
  target: [2, 0, 0]
  voltage_kv: 300
  thickness_nm: 20
  tilt_mrad: [0, 0]
  exact_bragg: true
  beam_cutoff: 5.0
  potential_cutoff: 12.0
xmcd:
  path: Fe_bcc_fm_k24_native.xmcd
  element: Fe
  edge: "L2,3"
  selected_ev: {L3: 688.793, L2: 701.166}
  magnetization_crystal: [0, 0.1414213562373095, 0.9899494936611665]
  handedness: RP_minus_LP_in_declared_axis
detector:
  centers: [[0.34885749171463465, 0.34885749171463465],
            [0.34885749171463465, -0.34885749171463465]]
  radius: 0.11163439736877726
  halfwidth: 0.6146869004011861
  grid: 65
  subpixels: 128
solver:
  propagation: bloch
  channeling_model: double
  energy_scope: edges
  depth: 257
  angular_maps: false
```

All cutoffs and detector coordinates are in reciprocal angstroms in the
crystallographic convention. Detector centers are `[qx, qy]`, in A then B
order. `depth` is the number of depth samples. As in a project-backed YAML
run, CLI thickness overrides replace the YAML thickness, and mistilt offsets
are added after the reference tilt is resolved.

```powershell
emcd-sim run .\fe-017.yaml --thickness-nm 20 --output .\fe-20nm
```

## Export a standalone multisite calculation

```powershell
emcd-sim export-input "C:\Projects\Magnetite\calculations\<id>\project.json" --output .\magnetite-inputs
emcd-sim run .\magnetite-inputs\input.yaml --output .\magnetite-replay
emcd-sim run .\magnetite-inputs\input.yaml --thickness-nm 20 --output .\magnetite-20nm
```

Pass an individual, rerunnable multisite calculation and choose a new folder.
The export contains `input.yaml`, a crystal file, and the distinct MDFF source
files used by its site groups. It keeps the original CIF when it reproduces the
saved structure and atom order. Otherwise it writes a numeric crystal snapshot.
Copy the whole folder to move the case. The YAML resolves every input path
relative to itself. The original project and its result arrays are not inputs
to the new calculation.

Site indices refer to the complete crystal in zero-based input order. Atoms
not assigned to a group contribute to elastic propagation only. Each group
keeps its own crystal-frame moment direction and MDFF binding, including
which state of the physical reversal pair is used. Groups may share the same
MDFF file without sharing the same binding. The export keeps the recorded
tilt, energy samples and modeled windows, detector apertures, and solver
settings. Thickness and mistilt overrides work as they do for other inputs.
