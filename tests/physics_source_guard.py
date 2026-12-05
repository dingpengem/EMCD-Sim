"""Explicit versioned guard: register approved changes, never self-update."""
from pathlib import Path
import hashlib
import json
import base64
import zlib

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = Path(__file__).parent/'fixtures/physics_source_manifest_v1.json'
CONVENTION = 'forward_born_dagger_g_minus_h_v1'
CURRENT_KERNEL_BASE='cdb8836388c5ccc5ae7a614b47894c0ab158a824'
# Exact complete pre-refactor kernels, read from CURRENT_KERNEL_BASE rather
# than regenerated from the candidate. Ordinary UI registration cannot approve
# changed kernels. Original convention-version identities remain below.
CURRENT_KERNELS={
    'src/emcd_sim/single_channeling_tensor.py':'3a4767dd7b390be137670dc054c84570f34733b3c0338d47474670b6204b206e',
    'src/emcd_sim/double_channeling.py':'687955a3bdf9ac15db7a806c3e2f14d86a5ba0535134798fb4967ea0c254c5aa',
    'src/emcd_sim/multislice_double_channeling.py':'06fa30e2c969a1c669ead3b91d84516832126e71be8b09054e293625c14435a8',
}


# Undo only the reviewed import-line relocations for the existing byte check.
KERNEL_PATHS = {
    'src/emcd_sim/single_channeling_tensor.py': 'src/emcd_sim/inelastic_transitions/single_channeling.py',
    'src/emcd_sim/double_channeling.py': 'src/emcd_sim/inelastic_transitions/bloch_double_channeling.py',
    'src/emcd_sim/multislice_double_channeling.py': 'src/emcd_sim/elastic_propagation/multislice_fft.py',
}
_IMPORT_RELOCATIONS = {
    'src/emcd_sim/single_channeling_tensor.py': (
        ('from emcd_sim.magnetic_sites.active_atoms import single_site_phase_matrix', 'from .ionization_sites import single_site_phase_matrix'),
        ('from emcd_sim.elastic_propagation.beam_basis import depth_coherence', 'from .elastic import depth_coherence'),
        ('from emcd_sim.crystal_geometry.electron_beam import characteristic_qz_angstrom_inv', 'from .geometry import characteristic_qz_angstrom_inv'),
        ('from emcd_sim.inelastic_transitions.tensors import DipoleTensor, cycles_to_angular_q', 'from .mdff_tensor import DipoleTensor, cycles_to_angular_q'),
        ('from emcd_sim.detector_response.result_types import EMCDSimulation, SimulationResult', 'from .simulation import EMCDSimulation, SimulationResult'),
    ),
    'src/emcd_sim/double_channeling.py': (
        ('from emcd_sim.crystal_geometry.electron_beam import Microscope, electron_wavelength_angstrom, characteristic_qz_angstrom_inv', 'from .geometry import Microscope, electron_wavelength_angstrom, characteristic_qz_angstrom_inv'),
        ('from emcd_sim.elastic_propagation.bloch_wave import PhysicalElasticModel', 'from .physical_elastic import PhysicalElasticModel'),
        ('from emcd_sim.memory_budget import reserve_memory', 'from .gui.memory_budget import reserve_memory'),
        ('from emcd_sim.cancellation import check_cancelled', 'from .cancellation import check_cancelled'),
        ('    from emcd_sim.detector_response.result_types import SimulationResult', '    from .simulation import SimulationResult'),
    ),
    'src/emcd_sim/multislice_double_channeling.py': (
        ('from emcd_sim.cancellation import check_cancelled', 'from .cancellation import check_cancelled'),
        ('from emcd_sim.crystal_geometry.electron_beam import electron_wavelength_angstrom, characteristic_qz_angstrom_inv', 'from .geometry import electron_wavelength_angstrom, characteristic_qz_angstrom_inv'),
        ('from emcd_sim.inelastic_transitions.bloch_double_channeling import dipole_kernel, equivalent_site_phases', 'from .double_channeling import dipole_kernel,equivalent_site_phases'),
        ('from emcd_sim.memory_budget import reserve_memory', 'from .gui.memory_budget import reserve_memory'),
        ('        from emcd_sim.crystal_geometry.orientation import infer_zone', '        from .crystallography import infer_zone'),
        ('        from emcd_sim.crystal_geometry.projected_cell import ProjectedGeometry', '        from .projected_geometry import ProjectedGeometry'),
        ('        from emcd_sim.elastic_propagation.projected_potential import potential_site_labels', '        from .projected_potential import potential_site_labels'),
        ('        from emcd_sim.elastic_propagation.projected_potential import prepare_projected_potential', '        from .projected_potential import prepare_projected_potential'),
        ('    from emcd_sim.crystal_geometry.projected_cell import fft_shape', '    from .projected_geometry import fft_shape'),
        ('    from emcd_sim.detector_response.result_types import SimulationResult', '    from .simulation import SimulationResult'),
        ('    from emcd_sim.inelastic_transitions.bloch_double_channeling import intensities_from_response', '    from .double_channeling import intensities_from_response'),
    ),
}


def reviewed_kernel_bytes(path, raw):
    """Authenticate the whole kernel in its original import layout."""
    lines = raw.decode('utf-8-sig').replace('\r\n', '\n').split('\n')
    for current, earlier in _IMPORT_RELOCATIONS[path]:
        assert lines.count(current) == 1, 'Unregistered physics change: '+KERNEL_PATHS[path]
        lines[lines.index(current)] = earlier
    return '\n'.join(lines).encode('utf-8')


def canonical_sha256(content):
    text = content.decode('utf-8-sig').replace('\r\n', '\n')
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def recorded_kernel_sources():
    """Exact pre-generalization source, not a reconstruction of current code."""
    from mdff_usability_source_scope import readability_scope
    scope,_=readability_scope()
    return {path:zlib.decompress(base64.b85decode(content)) for path,content in scope['legacy_kernels'].items()}


def assert_registered_sources(overrides=None):
    from single_element_source_guard import assert_current_extension
    # The complete current files, including grouping, buffers and admission,
    # retain their strict versioned identities. Original convention pins below
    # authenticate the actual recorded kernel version, without rewriting code.
    original_names={live:archived for archived,live in KERNEL_PATHS.items()}
    review_overrides={original_names.get(path,path):value for path,value in (overrides or {}).items()}
    assert_current_extension(review_overrides)
    manifest = json.loads(MANIFEST.read_text(encoding='utf-8'))
    assert manifest['schema'] == 1 and manifest['active'] == CONVENTION
    historical=recorded_kernel_sources()
    for name, item in manifest['versions'][CONVENTION]['files'].items():
        path=KERNEL_PATHS[name]
        content=(overrides or {}).get(path)
        if content is None:content=(ROOT/path).read_bytes()
        assert canonical_sha256(reviewed_kernel_bytes(name,content))==CURRENT_KERNELS[name],(
            f'Unregistered physics change: {name}; current kernel differs from the frozen pre-refactor source')
        assert canonical_sha256(historical[name]) == item['canonical_sha256'], (
            f'Unregistered physics change: {name}; review physics and register a new convention/version explicitly')
    return manifest
