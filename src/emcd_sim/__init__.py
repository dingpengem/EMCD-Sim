"""Production BW/FFT and tensor-based EMCD runtime interfaces.

Projected IAM and approximate MDFF models remain research approximations.
"""

from emcd_sim.crystal_geometry.lattice import Crystal, fcc_nickel
from emcd_sim.elastic_propagation.beam_basis import BeamSet, depth_coherence
from emcd_sim.elastic_propagation.bloch_wave import PhysicalElasticModel
from emcd_sim.elastic_propagation.potentials import IndependentAtomPotential, nickel_lobato_factor
from emcd_sim.crystal_geometry.electron_beam import Microscope, electron_wavelength_angstrom
from emcd_sim.detector_response.apertures import VirtualDetector
from emcd_sim.detector_response.result_types import EMCDSimulation, SimulationResult
from emcd_sim.inelastic_transitions.tensors import TransitionDataset, DipoleTensor, dipole_tensor_from_transitions, cycles_to_angular_q
from emcd_sim.inelastic_transitions.single_channeling import run_tensor_single_channeling

__version__ = "0.9.0b3"
__display_version__ = "v0.9.0-beta.3"
__all__ = [
    "Crystal", "fcc_nickel", "BeamSet", "PhysicalElasticModel",
    "IndependentAtomPotential", "nickel_lobato_factor", "depth_coherence",
    "Microscope", "VirtualDetector", "electron_wavelength_angstrom",
    "EMCDSimulation", "SimulationResult",
    "TransitionDataset", "DipoleTensor", "dipole_tensor_from_transitions", "cycles_to_angular_q", "run_tensor_single_channeling",
]
