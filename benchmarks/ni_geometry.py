"""FCC Ni physical-model construction and paired-aperture geometry."""
from dataclasses import dataclass, replace

import numpy as np

from emcd_sim.crystal_geometry.lattice import fcc_nickel
from emcd_sim.crystal_geometry.projected_cell import ProjectedGeometry
from emcd_sim.elastic_propagation.potentials import IndependentAtomPotential, FourierCutoffPotential
from emcd_sim.elastic_propagation.beam_basis import BeamSet
from emcd_sim.crystal_geometry.electron_beam import Microscope
from emcd_sim.detector_response.apertures import VirtualDetector
from emcd_sim.detector_response.result_types import EMCDSimulation


def nickel_apertures(condition: str):
    """Nominal collection apertures in 000-centered reciprocal coordinates.

    Thales circle: 000--+200 for 2BC, and 000--±200 for 3BC.
    Geometry presets are not numerical optimization of EMCD SNR.
    """
    g200 = 2 / 3.524
    radius = 0.16 * g200
    if condition in {"two-beam", "near-2bc"}:
        return {
            "A": VirtualDetector((0.5*g200, 0.5*g200), radius),
            "B": VirtualDetector((0.5*g200, -0.5*g200), radius),
        }, None
    if condition == "symmetric-3bc":
        # Symmetric 3BC has four chiral positions and alternating signs:
        # (RU+LD) - (RD+LU). Two apertures on +200 side alone omit the
        # left/right symmetry cancellation of the classical double difference.
        return {
            "RU": VirtualDetector((0.5*g200, 0.5*g200), radius),
            "RD": VirtualDetector((0.5*g200, -0.5*g200), radius),
            "LU": VirtualDetector((-0.5*g200, 0.5*g200), radius),
            "LD": VirtualDetector((-0.5*g200, -0.5*g200), radius),
        }, {"A": ("RU", "LD"), "B": ("RD", "LU")}
    # Preserve original v0.3 systematic-row and zone-axis demonstrators.
    return {
        "A": VirtualDetector((0.55*g200, 0.52*g200), radius),
        "B": VirtualDetector((0.55*g200, -0.52*g200), radius),
    }, None


def nickel_physical_benchmark(tilt_mrad_xy: tuple[float, float] = (0, 0),
                              acceleration_kv: float = 200.0,
                              beam_order: int = 3,
                              debye_waller_b_angstrom2: float = 0.0,
                              zone2d_max_g_angstrom_inv: float | None = None,
                              max_beams: int = 25,
                              beams_override: BeamSet | None = None,
                              diffraction_condition: str = "systematic-row") -> EMCDSimulation:
    """FCC Ni neutral-atom physical-potential *entrance-only* EMCD benchmark.

    Default basis: (000), ±(200), ±(400), ±(600). The optionally centered
    ZOLZ basis is automatically selected from the FCC structure.
    The inelastic model is still deliberately illustrative, not quantitative.
    """
    from emcd_sim.elastic_propagation.potentials import IndependentAtomPotential
    from emcd_sim.elastic_propagation.bloch_wave import PhysicalElasticModel
    crystal = fcc_nickel()
    beams = (beams_override if beams_override is not None else
             BeamSet.systematic_row(beam_order) if zone2d_max_g_angstrom_inv is None else
             BeamSet.zolz(crystal, zone2d_max_g_angstrom_inv, max_beams))
    elastic = PhysicalElasticModel(
        crystal=crystal,
        microscope=Microscope(acceleration_kv, tilt_mrad_xy),
        beams=beams,
        potential=IndependentAtomPotential(
            crystal=crystal, debye_waller_b_angstrom2=debye_waller_b_angstrom2),
    )
    detectors, chiral_groups = nickel_apertures(diffraction_condition)
    return EMCDSimulation(
        elastic=elastic,
        detectors=detectors, chiral_groups=chiral_groups,
    )


@dataclass(frozen=True)
class NickelStudyGeometry:
    zone:tuple
    target:tuple
    a_angstrom:float=3.524
    @property
    def geometry(self):return ProjectedGeometry.from_crystal(fcc_nickel(self.a_angstrom),self.zone,self.target)
    @property
    def crystal(self):return self.geometry.crystal
    @property
    def frame(self):return self.geometry.frame
    @property
    def generators(self):return self.geometry.generators
    def beams(self,cutoff):return self.geometry.beams(cutoff)
    def harmonics(self,grid_points,cutoff):return self.geometry.harmonics(grid_points,cutoff)
    def bragg_tilt(self,kv=200.):return self.geometry.bragg_tilt(kv)
    def model(self,offset=0.,*,y_offset=0.,kv=200.,beam_cutoff=3.2,potential_cutoff=2.2,ideal=False):
        c=self.crystal;beams=BeamSet(((0,0,0),self.target)) if ideal else self.beams(beam_cutoff)
        p=FourierCutoffPotential(IndependentAtomPotential(c),potential_cutoff)
        e=PhysicalElasticModel(c,Microscope(kv,(self.bragg_tilt(kv)+offset,y_offset)),beams,p)
        g=c.g_vector(self.target)[0]
        detectors={k:VirtualDetector((g/2,s*g/2),.16*g) for k,s in (('A',1),('B',-1))}
        return replace(nickel_physical_benchmark(),elastic=e,detectors=detectors,chiral_groups=None)
