# Replay a saved calculation without the GUI

Install the wheel, then run:

+```powershell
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
