"""2BC/3BC chiral detector geometry and coordinate-frame regression tests."""
import numpy as np
import pytest

from benchmarks.ni_geometry import nickel_physical_benchmark
from emcd_sim.crystal_geometry.lattice import fcc_nickel
from runtime_fixtures import diffraction_preset as select_diffraction_setup
from emcd_sim.elastic_propagation.beam_basis import depth_coherence
from emcd_sim.inelastic_transitions.single_channeling import run_tensor_single_channeling, _tensor_angular_maps, historical_ni_site_phase_matrix
from emcd_sim.inelastic_transitions.xmcd_constrained import effective_tensor_from_xmcd


def make_sim(condition, moment=0.6):
    setup = select_diffraction_setup(condition, fcc_nickel())
    sim = nickel_physical_benchmark(
                                    tilt_mrad_xy=setup.tilt_mrad_xy,
                                    beams_override=setup.beams,
                                    diffraction_condition=condition)
    return setup, sim


def test_2bc_apertures_exact_transverse_thales_positions():
    g = 2 / 3.524
    for condition in ('two-beam', 'near-2bc'):
        _, sim = make_sim(condition)
        assert set(sim.detectors) == {'A', 'B'}
        for name, sign in [('A',1),('B',-1)]:
            x, y = sim.detectors[name].center_q_xy
            assert x == pytest.approx(g/2)
            assert y == pytest.approx(sign*g/2)
            # (x-g/2)^2+y^2=(g/2)^2: circle through 000 and +200.
            assert (x-g/2)**2+y*y == pytest.approx((g/2)**2)


def test_3bc_quadrant_double_difference_and_magnetic_reversal():
    _, sim = make_sim('symmetric-3bc')
    g = 2 / 3.524
    assert set(sim.detectors) == {'RU','RD','LU','LD'}
    assert sim.chiral_groups == {'A':('RU','LD'),'B':('RD','LU')}
    for name, (sx,sy) in {'RU':(1,1),'RD':(1,-1),
                          'LU':(-1,1),'LD':(-1,-1)}.items():
        assert sim.detectors[name].center_q_xy == pytest.approx((sx*g/2,sy*g/2))
    energies=np.array([852.7,870.0])
    plus=run_tensor_single_channeling(sim,effective_tensor_from_xmcd("data/wien2k_ni/Ni_fm.xmcd",energies),grid_size=45,depth_steps=24)
    _, simzero=make_sim('symmetric-3bc',0)
    _, simminus=make_sim('symmetric-3bc',-0.6)
    zero=run_tensor_single_channeling(simzero,effective_tensor_from_xmcd("data/wien2k_ni/Ni_fm.xmcd",energies,eta=0),grid_size=45,depth_steps=24)
    minus=run_tensor_single_channeling(simminus,effective_tensor_from_xmcd("data/wien2k_ni/Ni_fm.xmcd",energies,eta=-1),grid_size=45,depth_steps=24)
    np.testing.assert_allclose(plus.chiral_spectrum('A'),
                               plus.detector_spectra['RU']+plus.detector_spectra['LD'])
    np.testing.assert_allclose(plus.difference(),-minus.difference(),atol=1e-11)
    assert np.max(np.abs(zero.difference())) < 1e-11
    assert np.abs(plus.asymmetry()[0]) > 1e-4
    np.testing.assert_allclose(plus.chiral_spectrum('A')+minus.chiral_spectrum('A'),
                               2*zero.chiral_spectrum('A'),atol=1e-10)


def test_reciprocal_coordinate_is_transmitted_beam_centered():
    _, sim = make_sim('symmetric-3bc')
    coh = depth_coherence(sim.elastic,30,16)
    qx=np.array([[0.25,-0.25]])
    qy=np.array([[0.25,-0.25]])
    t=effective_tensor_from_xmcd("data/wien2k_ni/Ni_fm.xmcd",np.array([852.7,870.])).tensor_angstrom2_per_ev[0]
    n1,m1=_tensor_angular_maps(sim,t,852.7,coh,historical_ni_site_phase_matrix(sim),qx,qy)
    from emcd_sim.crystal_geometry.electron_beam import Microscope
    from emcd_sim.elastic_propagation.bloch_wave import PhysicalElasticModel
    # Construct a different incident tilt but hold the *same* coherence matrix.
    # An angle-dependent shift in q at this stage would be a coordinate error.
    tilted = PhysicalElasticModel(sim.elastic.crystal,Microscope(200,(11,37)),sim.elastic.beams)
    from dataclasses import replace
    n2,m2=_tensor_angular_maps(replace(sim,elastic=tilted),t,852.7,coh,historical_ni_site_phase_matrix(sim),qx,qy)
    np.testing.assert_allclose(n1,n2,atol=1e-12)
    np.testing.assert_allclose(m1,m2,atol=1e-12)
