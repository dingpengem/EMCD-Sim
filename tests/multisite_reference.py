"""Independent, unbatched references for site-channel scheduling tests.

Use the same local-event kernel, but evaluate an entire group's active query
before accumulation instead of retaining the production scheduler's blocks.
"""
import numpy as np

from emcd_sim.cancellation import check_cancelled
from emcd_sim.inelastic_transitions.group_single_channeling import _group_intensity_pair, _validate_multisite_inputs
from emcd_sim.inelastic_transitions.site_energy_windows import _empty_group_intensities, _spectrum_result
from emcd_sim.inelastic_transitions.source_providers import prepare_site_group_providers, source_for
from emcd_sim.magnetic_sites.active_atoms import single_site_phase_matrix
from emcd_sim.magnetic_sites.site_groups import MultiSiteIonization


def unbatched_group_intensities(model, sites, coherence, energy_ev, qx, qy, *,
                                crystal_to_microscope, thickness_nm=30.,
                                reverse_magnetization=False, cancelled=None):
    """Return query-point intensities with energy as the leading array axis.

    ``model`` contains the complete oriented elastic crystal and ordered beam
    basis. ``coherence`` is its depth-averaged incoming coherence (BW or MS),
    including any projection leakage; its trace is never renormalized.
    ``sites`` is the Stage 1 snapshot in the original crystal Cartesian frame.
    The supplied proper rotation maps that frame to the microscope frame.

    Every provider must cover every requested energy. Each group supplies its
    explicit plus/minus pair; global reversal exchanges ALL pairs, leaving the
    elastic state, detectors and local frames fixed. Real/imaginary tensor
    decomposition is only an internal kernel operation, not magnetic parity.

    Group arrays are means per group atom. Total arrays are means per selected
    ionizing atom; weighted_sum arrays are the unnormalized multiplicity sums.
    All retain declared source amplitudes and are relative, uncalibrated values.
    Query points are evaluated in bounded batches, with cancellation checkpoints.
    """
    rotation,positions,energy,qx,qy,coherence=_validate_multisite_inputs(
        model,sites,coherence,energy_ev,qx,qy,crystal_to_microscope,thickness_nm,reverse_magnetization,cancelled)

    prepared = prepare_site_group_providers(sites, energy, rotation)
    groups = {}
    weighted = np.zeros((2, len(energy)) + qx.shape)
    for group, tensors, source in prepared:
        phase = single_site_phase_matrix(model.elastic.beams.hkl, positions[list(group.indices)])
        pair=tensors[::-1] if reverse_magnetization else tensors
        raw=_group_intensity_pair(model,coherence,phase,energy,
            [tensor.tensor_angstrom2_per_ev for tensor in pair],qx,qy,thickness_nm,cancelled)
        weighted += group.multiplicity * raw
        groups[group.group_id] = dict(
            plus=raw[0], minus=raw[1], element=group.element,
            indices=group.indices, multiplicity=group.multiplicity,
            magnetization_crystal=group.magnetization, source=source,
            normalization=group.normalization)

    # Preserve existing source identity safeguards through calculation completion.
    for group in sites.groups:
        check_cancelled(cancelled)
        source_for(group.mdff_reference)
    count = sum(group.multiplicity for group in sites.groups)
    plus, minus = weighted / count
    return dict(
        energy_ev=energy.copy(), qx_angstrom_inv=qx.copy(), qy_angstrom_inv=qy.copy(),
        groups=groups,
        total=dict(plus=plus, minus=minus, even=(plus + minus) / 2, odd=(plus - minus) / 2),
        weighted_sum=dict(plus=weighted[0], minus=weighted[1]),
        metadata=dict(normalization='mean_per_selected_ionizing_atom',
                      selected_atom_count=count, weighted_sum_normalization='sum_over_selected_atoms',
                      crystal_to_microscope=rotation.tolist(), thickness_nm=float(thickness_nm),
                      global_reversal=reverse_magnetization,
                      parity='even=(I_plus+I_minus)/2; odd=(I_plus-I_minus)/2',
                      intensity_convention='Declared provider amplitudes; relative, no absolute or cross-element calibration'))


def unbatched_windowed_intensities(model, structure, sites, coherence, plan, qx, qy, *,
                                crystal_to_microscope, thickness_nm,
                                reverse_magnetization=False, cancelled=None):
    """Contract groups on their full active grid, then sum intensities."""
    energy = plan['energy_ev']
    cohorts = {}
    for group in sites.groups:
        indices = tuple(np.flatnonzero(plan['active'][group.group_id]))
        if indices:
            cohorts.setdefault(indices, []).append(group)
    groups, weighted = _empty_group_intensities(sites, plan, np.shape(qx))
    for indices, selected_groups in cohorts.items():
        check_cancelled(cancelled)
        selection = np.asarray(indices)
        subset = MultiSiteIonization(structure, selected_groups)
        raw = unbatched_group_intensities(model, subset, coherence, energy[selection], qx, qy,
            crystal_to_microscope=crystal_to_microscope, thickness_nm=thickness_nm,
            reverse_magnetization=reverse_magnetization, cancelled=cancelled)
        for group in selected_groups:
            for state, label in enumerate(('plus', 'minus')):
                value = raw['groups'][group.group_id][label]
                groups[group.group_id][label][selection] = value
                weighted[state, selection] += group.multiplicity * value
        del raw
    check_cancelled(cancelled)
    return _spectrum_result(sites,plan,groups,weighted,crystal_to_microscope,thickness_nm,reverse_magnetization)
