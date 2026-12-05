"""Checkpoint A: independent algebra/units tests; no Ni benchmark dependency."""
import numpy as np
from numpy.testing import assert_allclose
from emcd_sim.inelastic_transitions.bloch_double_channeling import dipole_kernel
from emcd_sim.inelastic_transitions.tensors import DipoleTensor


def contract_cartesian(vectors, tensor):
    """v T^T v*, for forward excitation with d=<core|r|final>."""
    return np.einsum('...a,ba,...b->...', vectors, tensor, vectors.conj()).real


def test_mdff_hermitian_reversal_and_antisymmetric_sign():
    d = np.array([1, 1j, 0])
    t = np.outer(d, d.conj())
    q = np.array([[.2,.3,-.1],[-.4,.2,-.1]])
    s = q@t@q.T
    assert_allclose(s, s.conj().T)
    assert_allclose(q@t.conj()@q.T, s.conj())
    # Txy=-i => Im(S(q,q'))=-(qx*q'y-qy*q'x).
    assert_allclose(s[0,1].imag, -(q[0,0]*q[1,1]-q[0,1]*q[1,0]))
    dt = DipoleTensor(np.array([800.]), t[None], 'synthetic exact transition')
    assert_allclose(dt.mdff(q[:,None],q[None,:])[0], s)


def test_direct_transition_sum_vs_complex_mdff_contraction():
    rng = np.random.default_rng(581)
    d = rng.normal(size=(4,3))+1j*rng.normal(size=(4,3))
    t = d.T@d.conj()
    q = rng.normal(size=(5,3))
    a = rng.normal(size=5)+1j*rng.normal(size=5)
    kernel = dipole_kernel(q)
    reference = sum(abs(sum(a[g]*np.dot(kernel[g],dn.conj()) for g in range(5)))**2 for dn in d)
    mdff = kernel@t.T@kernel.T
    assert_allclose(np.einsum('g,h,gh',a,a.conj(),mdff),reference,atol=1e-12)
    assert_allclose(contract_cartesian(a@kernel,t),reference,atol=1e-12)
    assert reference >= 0
    assert not np.isclose(reference,np.einsum('g,g,gg',a,a.conj(),mdff).real)


def test_momentum_units_and_phase_conjugation():
    q = np.array([.5,-.3,-.1])
    assert_allclose(dipole_kernel(q), q/(2*np.pi*np.dot(q,q)))
    assert_allclose(dipole_kernel(2*q),dipole_kernel(q)/2)
    v = np.array([1,1j,0])
    t = np.outer(v,v.conj())
    assert_allclose(contract_cartesian(v,t),4,atol=1e-14)
    assert_allclose(contract_cartesian(v.conj(),t),0)
    even = contract_cartesian(v,t.real)
    odd = contract_cartesian(v,1j*t.imag)
    assert_allclose(contract_cartesian(v,t),even+odd)
    assert_allclose(contract_cartesian(v,t.conj()),even-odd)
    assert_allclose(contract_cartesian(v*np.exp(.74j),t.conj()),even-odd)


def test_atomic_transition_provider_uses_same_complex_contraction():
    from emcd_sim.historical_ni import NiLocalConfig, ni_local_transitions
    from emcd_sim.inelastic_transitions.tensors import dipole_tensor_from_transitions, gaussian_broadening_ev
    cfg=NiLocalConfig(eg_up_holes=.1,t2g_up_holes=.1,eg_down_holes=.6,t2g_down_holes=.6)
    ds=ni_local_transitions(cfg)
    energy=np.array([852.7,870.])
    tensor=dipole_tensor_from_transitions(ds,energy,.6)
    v=np.array([.2+.1j,.3-.4j,-.1+.02j])
    line=gaussian_broadening_ev(energy,ds.energy_ev,.6)
    direct=line@(ds.weights*np.abs(ds.dipoles_angstrom.conj()@v)**2)
    assert_allclose([contract_cartesian(v,t) for t in tensor.tensor_angstrom2_per_ev],direct,rtol=1e-13)
    assert (direct>0).all()
