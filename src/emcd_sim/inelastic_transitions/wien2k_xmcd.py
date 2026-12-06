"""Read and inspect WIEN2k joint XMCD spectra, with an optional original Ni audit."""
from __future__ import annotations
from pathlib import Path
from dataclasses import dataclass
import hashlib
import numpy as np

from emcd_sim.provenance import reference_source

@dataclass(frozen=True)
class XMCDSpectrum:
    energy_ev: np.ndarray
    right: np.ndarray
    left: np.ndarray
    source_sha256: str

    @property
    def nonmagnetic(self):
        return (self.right + self.left) / 2

    @property
    def dichroic(self):
        return (self.right - self.left) / 2

def load_wien2k_xmcd(path: str | Path) -> XMCDSpectrum:
    path = Path(path)
    a = np.loadtxt(path, comments="#", ndmin=2)
    if a.ndim != 2 or a.shape[1] != 5 or len(a) < 2:
        raise ValueError("Expected 5 columns: energy, RP, LP, XMCD, XAS")
    if not np.all(np.isfinite(a)) or np.any(a[:,0] <= 0) or np.any(np.diff(a[:,0]) <= 0):
        raise ValueError("Invalid energy sampling")
    if np.any(a[:,1:3] < 0):
        raise ValueError("Negative polarization intensity")
    scale = max(float(np.max(np.abs(a[:,1:]))), 1e-20)
    if not np.allclose(a[:,1]-a[:,2], a[:,3], atol=5e-6*scale, rtol=5e-5):
        raise ValueError("XMCD mismatch with RP - LP")
    if not np.allclose(a[:,1]+a[:,2], a[:,4], atol=5e-6*scale, rtol=5e-5):
        raise ValueError("XAS mismatch with RP + LP")
    return XMCDSpectrum(a[:,0].copy(), a[:,1].copy(), a[:,2].copy(),
                        hashlib.sha256(path.read_bytes()).hexdigest())


def inspect_xmcd_source(path):
    """Basic import is independent of optional original WIEN2k companion audit."""
    s=load_wien2k_xmcd(path); n=s.nonmagnetic
    maxima=np.flatnonzero((n[1:-1]>n[:-2]) & (n[1:-1]>=n[2:]))+1
    peaks=[]
    for i in sorted(maxima,key=lambda i:n[i],reverse=True):
        if all(abs(s.energy_ev[i]-s.energy_ev[j])>8 for j in peaks):peaks.append(i)
        if len(peaks)==2:break
    selected=None
    if len(peaks)==2:
        selected={}
        for edge,i in zip(('L3','L2'),sorted(peaks)):
            ix=np.flatnonzero(abs(s.energy_ev-s.energy_ev[i])<=3)
            selected[edge]=float(s.energy_ev[ix[np.argmax(abs(s.dichroic[ix]))]])
    info=dict(sha256=s.source_sha256,bounds=[float(s.energy_ev[0]),float(s.energy_ev[-1])],
              selected=selected,provenance='Five-column validated. User must declare source magnetic axis, RP/LP convention and edge assignment.',audit=None)
    suffixes=('raw1','raw2','broad1','broad2','rawxmcd','inso','injoint','inc')
    if Path(path).resolve()==reference_source().resolve() and all(Path(path).with_suffix('.'+k).exists() for k in suffixes):
        from emcd_sim.inelastic_transitions.wien2k_audit import energy_audit
        info['audit']=energy_audit(path);info['selected']=info['audit']['selected_magnetic_energies_ev']
        info['provenance']='Original Ni companion audit passed; cubic [001], native unshifted L3/L2.'
    return info
