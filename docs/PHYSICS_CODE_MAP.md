# Physics code map

Start at **[forward_pipeline.calculate](../src/emcd_sim/forward_pipeline.py)**.
It is the shared entry point for the desktop, scientific scripts, and tests.
It accepts an explicit crystal, geometry and response settings, plus optional
site groups and modeled energy windows. It does not choose a material or an
ionization source when the caller omits one. The GUI collects and validates
user choices, runs the same calculation in a worker, and presents saved or
new arrays.

Paths below are relative to `src/emcd_sim/`.

```text
forward_pipeline.py                  calculation order and resource admission
forward_settings.py                  uniform, declared-source and grouped inputs
crystal_geometry/
  lattice.py                         cell, fractional positions, reciprocal vectors
  orientation.py                     zone axis, target basis and reciprocal plane
  structure.py                       crystal settings, Bragg tilt and excitation errors
  electron_beam.py                    wavelength, tilt and longitudinal transfer
  projected_cell.py                   transverse FFT cell and integer generators
magnetic_sites/
  active_atoms.py                     localized events and site phase factors
  site_groups.py                      disjoint active groups and multiplicities
  symmetry_groups.py                  crystallographic equivalence
  moment_directions.py                local M directions and tensor frame rotation
elastic_propagation/
  potentials.py, projected_potential.py  IAM factors and FFT potential
  factor_providers.py                  explicit elastic-factor model selection
  adaptive_factors.py, tabulated_factors.py  scattering-factor source implementations
  beam_basis.py                        finite beam support and depth coherence
  bloch_wave.py                        Bloch eigenproblem and incident amplitudes
  multislice_fft.py                    FFT split step, incident and reciprocal exit waves
  dispatch.py                         incoming solver selection and detector batches
  sampling_plan.py                    numerical settings, memory and solver comparison
inelastic_transitions/
  tensors.py                           dipole transitions and spectral MDFF tensors
  source_providers.py                  declared sources, coverage and preparation
  edge_sampling.py                     selected energies and native spectrum support
  xmcd_constrained.py, declared_xmcd.py  XMCD-constrained tensor route
  wien2k_xmcd.py, wien2k_audit.py        spectrum reading, source inspection and original Ni audit
  atomic_model.py, atomic_dipoles.py    atomic-model tensor route
  manual_tensor.py, imported_tensor.py manual or imported tensor route
  single_channeling.py                 entrance-only localized tensor contraction
  bloch_double_channeling.py           post-loss Bloch states and two-way contraction
  group_single_channeling.py           per-site and per-group entrance-only response
  group_double_channeling.py           per-site response with reciprocal exit waves
  site_energy_windows.py               per-site coverage and the common loss axis
  group_integration.py                 bounded detector reduction of site responses
detector_response/
  apertures.py                         circular supports and fractional pixel weights
  signals.py                           aperture integrals, spectra and percentages
  angular_maps.py                      reflected aperture pairs and signed maps
  results.py                           assemble project/plot arrays and edge readouts
  result_types.py                      low-level tensor-calculation input/output records
gui/                                   controls, workers, display and project I/O
  result_export.py                     raw and derived result files and figure sidecars
acceptance/                            opt-in source and frozen application QA profiles
```

`historical_ni.py` and `transition_csv.py` retain the supported
`emcd-ni-local-mdff` and `emcd-import-transitions` commands. `study_presets.py`
contains the historical Ni [017] desktop preset and old-project defaults.
None of these paths is an implicit material default in the forward engine.
The independent FFT reference, the Ni benchmark geometry and the research
mirror diagnostics are outside the application in
[`tests/fft_reference.py`](../tests/fft_reference.py),
[`benchmarks/ni_geometry.py`](../benchmarks/ni_geometry.py) and
[`scripts/mirror_parity.py`](../scripts/mirror_parity.py), respectively.

## Trace one calculation

1. **Specify the specimen and incident beam.** The structure contains the
   entire crystal, including atoms that do not contribute an ionizing event.
   Zone and target define the beam frame. Tilt sets the transverse incident
   wavevector, and the chosen elastic provider supplies factors for all
   structural species. `beam_basis.py` enumerates the finite reciprocal
   support. For FFT, `projected_cell.py` and `projected_potential.py` provide
   the transverse sampling cell and potential. A Bragg target sets
   coordinates and excitation, not the material moment.
2. **Declare active sites and sources.** `site_groups.py` binds atom indices,
   multiplicity, moment and the input source for each active group.
   `source_providers.py` checks identities, frame, element and energy
   coverage before propagation or memory allocation. The XMCD route forms an
   axisymmetric tensor from `N=(RP+LP)/2` and `D=(RP-LP)/2`. The atomic model enumerates weighted dipole
   events and broadens them onto the requested energies. The manual and
   imported route validates the supplied Hermitian, positive semidefinite
   tensor pair or evaluates the declared analytical L2,3 model. No route
   silently substitutes Ni, extrapolates a spectrum or infers missing
   magnetic information.
3. **Propagate to each ionization depth.** The dispatch uses either
   `bloch_wave.py` or `multislice_fft.py`. Bloch waves solve the oriented
   finite-basis eigenproblem. FFT multislice alternates transmission through
   the projected potential and free propagation. The same incoming fields
   are shared across the active groups. Depth is in nm and the reciprocal
   coordinates used for apertures are cycles/Å.
4. **Apply the localized transition.** The single-channeling calculation
   contracts the incoming response with the tensor at each loss and includes
   the located atom's phase. For double channeling it also evaluates a
   post-loss reciprocal detector state through the **remaining thickness**
   `t - z`, from the exit face back to the ionization depth. The Bloch
   formulation prepares the outgoing eigenstates in
   `bloch_double_channeling.py`. The FFT formulation uses the same
   `multislice_fft.py` engine for the reciprocal exit wave. Local events add
   incoherently between distinct sites. The current contraction is
   `Re Tr(R T)`, with material indices reversed in the elementwise
   contraction. Reversal changes the declared tensors, not the elastic
   geometry or the detector.
5. **Reduce to detector data.** Fractional circular weights integrate each
   state's aperture spectra. Full angular maps are retained at the selected
   energies when requested. The same grid and fractional supports are used
   for detector-only energies. Group outputs are per-group-atom means.
   Combined outputs weight each group by its multiplicity divided by the
   selected-atom count, and `weighted_sum` retains the unnormalized sum.
   Omitted groups do not contribute signal outside their declared modeled
   windows. No extrapolated tails fill their absence.

For aperture `J`, `N_J=(I_J_plus+I_J_minus)/2` and
`M_J=(I_J_plus-I_J_minus)/2`. The magnetic difference is
`D_mag=M_A-M_B` and the nonmagnetic imbalance is `D_nonmag=N_A-N_B`.
Their sum equals `D_raw=I_A_plus-I_B_plus`. The primary signed raw percentage
is `100 D_raw/(I_A_plus+I_B_plus)`. The separately labeled reversal
percentages use `N_A+N_B`. A near-zero or invalid denominator yields an
undefined value, not an artificial zero. A reflected aperture-pair map
requires valid reflected supports and uses the same physical A/B pairing.

## Saved runs and historical reproduction

The project loader opens saved arrays without calculating them again. It
preserves original array values, source identities, and recorded build
provenance. Current input settings contain no post-edge scaling workflow.
If an older project requested that processing, its saved arrays remain
viewable, but the current application will not restore it as a runnable
calculation. Use the run's recorded software commit for exact reproduction.
The last development revision before this removal was
`b6bdb0c8d0169d12a5e75cdf18987fea4a63ea57`. For example,
`scripts/gui_stage_b_validation.py` requires the old post-edge workflow and
must run with the code from that revision or its original recorded revision.
The archived energy/angular sampling benchmark also uses that revision to
preserve its original settings and checkpoint identities.
Raw spectra, paired angular maps and reversal diagnostics remain supported.

The earlier refactor reports and acceptance records describe the names and
behaviors at their recorded revisions. They are not requirements to keep the
old module paths in a current checkout.

## Physical limits

The engine uses localized dipole transitions and a finite oriented ZOLZ
elastic support with a nonabsorbing projected independent-atom potential.
Double channeling adds outgoing elastic propagation after one inelastic
event, not a second ionization. The XMCD mapping is an effective model, not
a complete transition-wavefunction reconstruction. The atomic model is not
a quantitative DFT result. Intensities and derived percentages are relative,
and each configuration needs checks on beam support, depth, angular sampling
and detector coverage.
