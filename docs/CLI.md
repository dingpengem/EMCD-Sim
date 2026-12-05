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
