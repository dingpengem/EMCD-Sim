"""Decode standalone CIF and XMCD input into the existing calculation types."""
from math import isfinite
from pathlib import Path


_GEOMETRY_SETTINGS = {
    'zone', 'target', 'voltage_kv', 'beam_cutoff', 'potential_cutoff',
    'b_factor', 'basis_mode', 'elastic_provider',
}
_GEOMETRY_RECIPE = {'thickness_nm', 'tilt_mrad', 'exact_bragg'}
_SOLVER = {
    'propagation', 'channeling_model', 'depth', 'energy_scope', 'energy_sampling',
    'energy_points', 'angular_maps', 'angular_evaluation', 'systematic_row',
    'worker_mode', 'parallel_workers', 'memory_mode', 'memory_budget_mib',
    'fft_grid', 'slice_step',
}


def _mapping(value, name, *, required=(), optional=()):
    if not isinstance(value, dict) or not all(isinstance(k, str) for k in value):
        raise ValueError(f'YAML {name} must be a mapping with named fields')
    missing = set(required) - value.keys()
    extra = value.keys() - set(required) - set(optional)
    if missing:
        raise ValueError(f'YAML {name} is missing {", ".join(sorted(missing))}')
    if extra:
        raise ValueError(f'Unknown YAML {name} fields: {", ".join(sorted(extra))}')
    return value


def number(value, name):
    if type(value) not in (int, float) or not isfinite(value):
        raise ValueError(f'YAML {name} must be a finite number')
    return float(value)


def _vector(value, size, name, *, integer=False):
    if not isinstance(value, list) or len(value) != size:
        raise ValueError(f'YAML {name} must have {size} components')
    if integer:
        if not all(type(v) is int for v in value):
            raise ValueError(f'YAML {name} must use integer indices')
        return tuple(value)
    return tuple(number(v, name) for v in value)


def _file(value, name, directory):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f'YAML {name} must be a file path')
    path = (directory / Path(value).expanduser()).resolve()
    if not path.is_file():
        raise FileNotFoundError(f'YAML {name} file not found: {path}')
    return path


def _detector(data):
    fields = _mapping(data, 'detector', required={'centers', 'radius'},
                      optional={'halfwidth', 'grid', 'subpixels'})
    centers = fields['centers']
    if not isinstance(centers, list) or len(centers) != 2:
        raise ValueError('YAML detector.centers must list two [qx, qy] pairs in A, B order')
    return dict(fields, centers=tuple(_vector(c, 2, 'detector.centers') for c in centers),
                radius=number(fields['radius'], 'detector.radius'))


def _controls(detector, solver):
    values = dict(_detector(detector), **_mapping(solver, 'solver', optional=_SOLVER))
    for name in {'depth', 'grid', 'subpixels', 'fft_grid', 'energy_points', 'parallel_workers',
                 'memory_budget_mib'} & values.keys():
        if type(values[name]) is not int:
            raise ValueError(f'YAML {name} must be an integer')
    for name in {'angular_maps', 'systematic_row'} & values.keys():
        if type(values[name]) is not bool:
            raise ValueError(f'YAML {name} must be true or false')
    for name in {'halfwidth', 'slice_step'} & values.keys():
        values[name] = number(values[name], name)
    return values


def _xmcd_settings(data, directory, controls):
    from emcd_sim.gui.project_io import sha256
    from emcd_sim.inelastic_transitions.imported_tensor import CONVENTION
    from emcd_sim.inelastic_transitions.source_providers import settings_for_provider

    fields = _mapping(data, 'xmcd', required={'path', 'element', 'edge', 'selected_ev',
                      'magnetization_crystal', 'handedness'},
                      optional={'eta', 'beta', 'reference_tensor_scale_angstrom2_per_ev',
                                'source', 'validity'})
    path = _file(fields['path'], 'xmcd.path', directory)
    selected = fields['selected_ev']
    if not isinstance(selected, dict) or not selected or not all(isinstance(k, str) for k in selected):
        raise ValueError('YAML xmcd.selected_ev must map named edges to energies in eV')
    declaration = dict(
        element=fields['element'], edge=fields['edge'],
        selected_ev={edge: number(ev, 'xmcd.selected_ev') for edge, ev in selected.items()},
        magnetization_crystal=_vector(fields['magnetization_crystal'], 3, 'xmcd.magnetization_crystal'),
        handedness=fields['handedness'], convention=CONVENTION,
        eta=number(fields.get('eta', 1.), 'xmcd.eta'), beta=number(fields.get('beta', 1.), 'xmcd.beta'),
        normalization='source_max_nonmagnetic', status='physical_source_unvalidated',
        magnetic_state='uniform_fm', reversal_assumption='axisymmetric_XMCD_odd_shared_XAS',
        source=fields.get('source', f'Five-column XMCD spectrum {path.name}'),
        validity=fields.get('validity', 'Axisymmetric effective dipole tensor along the declared crystal axis'),
        source_sha256=sha256(path),
        reference_tensor_scale_angstrom2_per_ev=number(
            fields.get('reference_tensor_scale_angstrom2_per_ev', 1.),
            'xmcd.reference_tensor_scale_angstrom2_per_ev'),
    )
    return settings_for_provider(path, 'xmcd', declaration, **controls)


def standalone_inputs(path, document):
    from emcd_sim.crystal_geometry.structure import Structure
    from emcd_sim.gui.project_io import settings_from_dict

    data = _mapping(document, 'input', required={'structure', 'geometry', 'xmcd', 'detector'},
                    optional={'solver'})
    required = {'zone', 'target', 'voltage_kv', 'thickness_nm', 'beam_cutoff', 'potential_cutoff'}
    geo = _mapping(data['geometry'], 'geometry', required=required,
                   optional=(_GEOMETRY_SETTINGS | _GEOMETRY_RECIPE) - required)
    options = {k: v for k, v in geo.items() if k in _GEOMETRY_RECIPE}
    settings = {k: v for k, v in geo.items() if k in _GEOMETRY_SETTINGS}
    for name in ('zone', 'target'):
        settings[name] = _vector(settings[name], 3, f'geometry.{name}', integer=True)
    for name in {'voltage_kv', 'beam_cutoff', 'potential_cutoff', 'b_factor'} & settings.keys():
        settings[name] = number(settings[name], f'geometry.{name}')
    settings['voltage'] = settings.pop('voltage_kv')
    structure = Structure.from_cif(_file(data['structure'], 'structure', path.parent))
    cfg = _xmcd_settings(data['xmcd'], path.parent, _controls(data['detector'], data.get('solver', {})))
    return structure, settings_from_dict(settings, historical_ni=False), cfg, options
