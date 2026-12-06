"""Explicit historical Ni demonstration settings used by the GUI and project loader."""


def nickel_geometry_settings(**overrides):
    """Select the historical Ni [017]/200/300 kV demonstration geometry.

    Return the common geometry record. Explicit overrides preserve the old
    constructor semantics, including its fixed reference tilt.
    """
    from emcd_sim.crystal_geometry.structure import Settings
    from emcd_sim.crystal_geometry.electron_beam import electron_wavelength_angstrom
    defaults=dict(zone=(0,1,7),target=(2,0,0),
        tilt=(round(float(-1000*electron_wavelength_angstrom(300)/3.524),10),0.))
    defaults.update(overrides)
    return Settings(**defaults)
