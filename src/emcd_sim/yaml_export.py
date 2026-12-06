"""Export a saved multisite calculation as standalone inputs, not results."""
from dataclasses import asdict, replace
from hashlib import sha256
import json
from pathlib import Path

from .yaml_input import _DETECTOR, _SOLVER


def _check_bytes(path, raw, expected):
    if sha256(raw).hexdigest() != expected:
        raise ValueError(f'Source changed during export: {path}. Locate the original file and retry.')
    return raw


def _crystal_file(snapshot, source):
    from emcd_sim.crystal_geometry.structure import Structure, structure_snapshot, structures_match

    if source:
        path = Path(source['path'])
        if path.suffix.lower() == '.cif' and 'cartesian_positions' not in snapshot:
            # A CIF is portable only if reimporting it retains site order and identity.
            crystal = Structure.from_cif(path)
            fields = structure_snapshot(crystal)
            extras = ('atom_arrays', 'crystallographic_sites')
            if structures_match(snapshot, crystal) and all(fields.get(k) == snapshot.get(k) for k in extras):
                return 'crystal.cif', _check_bytes(path, path.read_bytes(), source['sha256'])
    numeric = {k: v for k, v in snapshot.items() if k not in {'source', 'sha256', 'description'}}
    return 'crystal.json', (json.dumps(numeric, indent=2, allow_nan=False) + '\n').encode('utf-8')


def _groups(state, sources, files):
    from emcd_sim.gui.project_io import portable_mdff_bytes
    from emcd_sim.inelastic_transitions.source_providers import source_for

    groups, added = [], {}
    for row in state['group_records']:
        if not row.get('enabled', True):
            continue
        name, reference = row['group_id'], row['mdff_reference']
        path = Path(sources[f'group:{name}']['path'])
        source_for(replace(reference, source=str(path)))
        identity = reference.model, reference.source_sha256
        if identity not in added:
            raw = portable_mdff_bytes(reference, path)
            if raw is None:  # Explicit export can also include verified external inputs.
                raw = path.read_bytes()
            extension = '.xmcd' if reference.model == 'xmcd' else '.json'
            filename = f'mdff-{len(added) + 1}{extension}'
            files[filename] = _check_bytes(path, raw, reference.source_sha256)
            added[identity] = filename
        direction = row['magnetization']
        mdff = dict(model=reference.model, path=added[identity],
                    magnetization_crystal=reference.magnetization, pair_reversed=reference.pair_reversed)
        if reference.site_indices is not None:
            mdff['site_indices'] = reference.site_indices
        if reference.model == 'xmcd':
            mdff['declaration'] = {k: v for k, v in reference.provider_declaration.items() if k != 'source_sha256'}
        groups.append(dict(id=name, element=row['element'], indices=row['indices'],
                           magnetization_crystal=direction, mdff=mdff))
    return groups


def _compact_samples(values, common):
    # Reuse the common list so PyYAML writes an anchor rather than duplicating it.
    samples = list(values)
    return common if samples == common else samples


def export_multisite(record, sources, energy, output):
    import yaml

    cfg = record['config']
    if cfg.model != 'multisite':
        raise ValueError('export-input currently supports saved multisite calculations.')
    state = record['configuration']
    crystal_name, crystal_bytes = _crystal_file(record['structure_snapshot'], sources.get('cif'))
    files = {crystal_name: crystal_bytes}
    groups = _groups(state, sources, files)
    settings = asdict(record['settings'])
    for original, key in (('tilt', 'tilt_mrad'), ('voltage', 'voltage_kv'), ('thickness', 'thickness_nm')):
        settings[key] = settings.pop(original)
    values = asdict(cfg)
    common = energy.tolist()
    multisite = dict(groups=groups, reverse_magnetization=state['reverse_magnetization'],
                     selected_edges=cfg.selected_edges, energy_ev=common)
    if state['energy_windows'] is not None:
        windows = {}
        for group, window in state['energy_windows'].items():
            windows[group] = dict(bounds_ev=window.bounds_ev)
            if window.energy_ev is not None:
                windows[group]['energy_ev'] = _compact_samples(window.energy_ev, common)
        multisite['energy_windows'] = windows
    document = dict(structure=crystal_name, geometry=settings,
                    detector={k: v for k, v in values.items() if k in _DETECTOR},
                    solver={k: v for k, v in values.items() if k in _SOLVER and v is not None},
                    multisite=multisite)
    manifest = (
        '# Standalone EMCD-Sim input. File paths are relative to this YAML.\n'
        '# Site indices are zero-based in crystal-file order. Unlisted atoms scatter elastically only.\n'
        '# Magnetization directions are in crystal Cartesian axes. Energy values are in eV.\n'
        + yaml.safe_dump(document, sort_keys=False)
    )
    output.mkdir(parents=True, exist_ok=False)
    for name, raw in files.items():
        with (output / name).open('xb') as stream:
            stream.write(raw)
    path = output / 'input.yaml'
    with path.open('x', encoding='utf-8', newline='\n') as stream:
        stream.write(manifest)
    return path
