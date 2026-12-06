"""Decode standalone crystal and MDFF inputs into the existing calculation types."""
from dataclasses import replace
import json
from math import isfinite
from pathlib import Path


_GEOMETRY_SETTINGS = {
    'zone', 'target', 'voltage_kv', 'beam_cutoff', 'potential_cutoff',
    'b_factor', 'basis_mode', 'elastic_provider',
}
_GEOMETRY_RECIPE = {'thickness_nm', 'tilt_mrad', 'exact_bragg'}
_DETECTOR = {'centers', 'radius', 'halfwidth', 'grid', 'subpixels'}
_SOLVER = {
    'propagation', 'channeling_model', 'depth', 'energy_scope', 'energy_sampling',
    'energy_points', 'angular_maps', 'angular_evaluation', 'systematic_row',
    'worker_mode', 'parallel_workers', 'memory_mode', 'memory_budget_mib',
    'fft_grid', 'slice_step', 'fft_generators',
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
                      optional=_DETECTOR - {'centers', 'radius'})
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
    generators = values.get('fft_generators')
    if generators is not None:
        if not isinstance(generators, list) or len(generators) != 2:
            raise ValueError('YAML fft_generators must contain two reciprocal lattice vectors')
        values['fft_generators'] = tuple(_vector(g, 3, 'fft_generators', integer=True) for g in generators)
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


def _structure(path):
    from emcd_sim.crystal_geometry.structure import Structure, restore_structure
    from emcd_sim.gui.project_io import sha256

    if path.suffix.lower() == '.json':
        snapshot = json.loads(path.read_text(encoding='utf-8'))
        return restore_structure(dict(snapshot, source=str(path), sha256=sha256(path)))
    return Structure.from_cif(path)


def _indices(value, name):
    if not isinstance(value, list) or not value or not all(type(i) is int for i in value):
        raise ValueError(f'YAML {name} must be a nonempty list of zero-based atom indices')
    return tuple(value)


def _energy_grid(values, name):
    if not isinstance(values, list) or not values:
        raise ValueError(f'YAML {name} must be a nonempty list of energies in eV')
    return tuple(number(value, name) for value in values)


def _selected_edges(values):
    if not isinstance(values, list):
        raise ValueError('YAML selected_edges must be a list of [label, energy in eV] pairs')
    edges = []
    for row in values:
        if not isinstance(row, list) or len(row) != 2 or not isinstance(row[0], str):
            raise ValueError('YAML selected_edges must be a list of [label, energy in eV] pairs')
        edges.append((row[0], number(row[1], 'multisite.selected_edges')))
    return tuple(edges)


def _group_mdff(data, name, directory):
    from emcd_sim.gui.project_io import sha256
    from emcd_sim.inelastic_transitions.source_providers import settings_for_provider, settings_for_source

    fields = _mapping(data, name, required={'path', 'model'},
                      optional={'magnetization_crystal', 'pair_reversed', 'declaration', 'site_indices'})
    path = _file(fields['path'], f'{name}.path', directory)
    model = fields['model']
    if model == 'imported' and 'declaration' not in fields:
        reference = settings_for_source(path)
    elif model == 'atomic' and 'declaration' not in fields:
        reference = settings_for_provider(path, model)
    elif model == 'xmcd' and isinstance(fields.get('declaration'), dict):
        declaration = dict(fields['declaration'], source_sha256=sha256(path))
        reference = settings_for_provider(path, model, declaration)
    else:
        raise ValueError(f'YAML {name} needs an atomic or imported source, or an XMCD source and declaration')
    binding = fields.get('pair_reversed', False)
    if type(binding) is not bool:
        raise ValueError(f'YAML {name}.pair_reversed must be true or false')
    axis = fields.get('magnetization_crystal')
    if axis is not None:
        reference = replace(reference, magnetization=_vector(axis, 3, f'{name}.magnetization_crystal'))
    indices = fields.get('site_indices')
    if indices is not None:
        reference = replace(reference, site_indices=_indices(indices, f'{name}.site_indices'))
    return replace(reference, pair_reversed=binding)


def _multisite(data, directory, structure, controls):
    from emcd_sim.forward_settings import MultiSiteForwardSettings
    from emcd_sim.inelastic_transitions.site_energy_windows import ModeledEdgeWindow
    from emcd_sim.magnetic_sites.site_groups import validate_site_rows

    fields = _mapping(data, 'multisite', required={'groups'},
                      optional={'reverse_magnetization', 'energy_ev', 'energy_windows', 'selected_edges'})
    if not isinstance(fields['groups'], list) or not fields['groups']:
        raise ValueError('YAML multisite.groups must be a nonempty list of site groups')
    rows = []
    for row in fields['groups']:
        row = _mapping(row, 'site group', required={'id', 'element', 'indices', 'mdff'},
                       optional={'magnetization_crystal'})
        group_id, element = row['id'], row['element']
        if not isinstance(group_id, str) or not isinstance(element, str):
            raise ValueError('YAML site group id and element must be strings')
        name = f'multisite.groups[{group_id}]'
        axis = row.get('magnetization_crystal')
        direction = None if axis is None else _vector(axis, 3, f'{name}.magnetization_crystal')
        rows.append((group_id, element, _indices(row['indices'], f'{name}.indices'), direction,
                     _group_mdff(row['mdff'], f'{name}.mdff', directory)))
    sites = validate_site_rows(structure.atoms, rows)
    reverse = fields.get('reverse_magnetization', False)
    if type(reverse) is not bool:
        raise ValueError('YAML multisite.reverse_magnetization must be true or false')
    energy = _energy_grid(fields['energy_ev'], 'multisite.energy_ev') if 'energy_ev' in fields else None
    windows = None
    if 'energy_windows' in fields:
        declared = _mapping(fields['energy_windows'], 'multisite.energy_windows',
                            optional={row[0] for row in rows})
        windows = {}
        for group, entry in declared.items():
            name = f'multisite.energy_windows[{group}]'
            entry = _mapping(entry, name, required={'bounds_ev'}, optional={'energy_ev'})
            samples = _energy_grid(entry['energy_ev'], f'{name}.energy_ev') if 'energy_ev' in entry else None
            windows[group] = ModeledEdgeWindow(_vector(entry['bounds_ev'], 2, f'{name}.bounds_ev'), samples)
    cfg = MultiSiteForwardSettings(selected_edges=_selected_edges(fields.get('selected_edges', [])), **controls)
    return cfg, dict(sites=sites, reverse_magnetization=reverse, energy_ev=energy, energy_windows=windows)


def standalone_inputs(path, document):
    from emcd_sim.gui.project_io import settings_from_dict

    data = _mapping(document, 'input', required={'structure', 'geometry', 'detector'},
                    optional={'xmcd', 'multisite', 'solver'})
    if ('xmcd' in data) == ('multisite' in data):
        raise ValueError('Standalone YAML needs exactly one of xmcd or multisite')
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
    structure = _structure(_file(data['structure'], 'structure', path.parent))
    controls = _controls(data['detector'], data.get('solver', {}))
    if 'multisite' in data:
        cfg, inputs = _multisite(data['multisite'], path.parent, structure, controls)
    else:
        cfg, inputs = _xmcd_settings(data['xmcd'], path.parent, controls), {}
    return structure, settings_from_dict(settings, historical_ni=False), cfg, options, inputs
