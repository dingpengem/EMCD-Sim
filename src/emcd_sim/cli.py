"""Run EMCD calculations headlessly or export their standalone inputs."""
import argparse
from dataclasses import replace
import json
from math import isfinite
from pathlib import Path
import sys

from .yaml_input import number as _yaml_number


def _calculation_manifest(path):
    path = path.expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f'Saved calculation manifest not found: {path}. Supply a project.json file, not a folder.')
    manifest = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(manifest, dict):
        raise ValueError('Expected a saved calculation manifest object.')
    if manifest.get('kind') == 'configuration' or 'calculations' in manifest:
        if manifest.get('calculations'):
            raise ValueError('This is a project collection. Select one run and pass its '
                             'calculations/<id>/project.json instead.')
        raise ValueError('This is an inputs-only project. Run and save a calculation in the GUI first, '
                         'then pass its calculations/<id>/project.json.')
    if manifest.get('kind') not in (None, 'result', 'calculation'):
        raise ValueError('This is not a saved EMCD calculation. Select its result manifest, not an elastic preview.')
    return path


def _parse_thickness_nm(value):
    from emcd_sim.crystal_geometry.structure import THICKNESS_INPUT_RANGE_NM

    lower, upper = THICKNESS_INPUT_RANGE_NM
    message = f'thickness must be a finite number from {lower:g} to {upper:g} nm inclusive'
    try:
        thickness = float(value)
    except ValueError:
        raise argparse.ArgumentTypeError(message) from None
    if not lower <= thickness <= upper:
        raise argparse.ArgumentTypeError(message)
    return thickness


def _parse_mistilt_mrad(value):
    message = 'mistilt must be a finite signed offset in mrad'
    try:
        offset = float(value)
    except ValueError:
        raise argparse.ArgumentTypeError(message) from None
    if not isfinite(offset):
        raise argparse.ArgumentTypeError(message)
    return offset


def _read_yaml(path):
    if path.suffix.lower() not in ('.yaml', '.yml'):
        return None

    import yaml

    data = yaml.safe_load(path.read_text(encoding='utf-8'))
    if not isinstance(data, dict):
        raise ValueError('YAML input must be a mapping for a standalone calculation or a project recipe')
    return data


def _geometry_options(geometry):
    if not isinstance(geometry, dict) or geometry.keys() - {'thickness_nm', 'tilt_mrad', 'exact_bragg'}:
        raise ValueError('YAML geometry accepts thickness_nm, tilt_mrad, and exact_bragg')
    geometry = dict(geometry)
    if type(geometry.get('exact_bragg', False)) is not bool:
        raise ValueError('YAML exact_bragg must be true or false')
    if 'thickness_nm' in geometry:
        geometry['thickness_nm'] = _parse_thickness_nm(_yaml_number(geometry['thickness_nm'], 'thickness_nm'))
    if 'tilt_mrad' in geometry:
        tilt = geometry['tilt_mrad']
        if not isinstance(tilt, list) or len(tilt) != 2:
            raise ValueError('YAML tilt_mrad must be an [x, y] pair')
        geometry['tilt_mrad'] = tuple(_yaml_number(v, 'tilt_mrad') for v in tilt)
    return geometry


def _replay_input(path, recipe):
    if recipe is None:
        return _calculation_manifest(path), {}
    if recipe.keys() - {'project', 'geometry'}:
        raise ValueError('A project-backed YAML recipe accepts only project and geometry')
    project = recipe['project']
    if not isinstance(project, str) or not project.strip():
        raise ValueError('YAML project must point to a saved calculation project.json')
    return _calculation_manifest(path.parent / Path(project).expanduser()), _geometry_options(recipe.get('geometry', {}))


def _effective_settings(structure, settings, cfg, recipe, thickness_nm, mistilt):
    from emcd_sim.crystal_geometry.structure import TILT_INPUT_RANGE_MRAD, align_bragg, geometry

    if 'tilt_mrad' in recipe:
        settings = replace(settings, tilt=recipe['tilt_mrad'])
    if 'thickness_nm' in recipe:
        settings = replace(settings, thickness=recipe['thickness_nm'])
    overrides = {}
    if thickness_nm is not None:
        overrides['thickness_nm'] = {'original': settings.thickness, 'effective': thickness_nm}
        settings = replace(settings, thickness=thickness_nm)
    if recipe.get('exact_bragg'):
        _, _, hkls, vectors, _ = geometry(structure, settings, systematic_row=cfg.systematic_row)
        if settings.target not in hkls:
            raise ValueError('The target must be in the beam basis to align it to exact Bragg')
        tilt = align_bragg(vectors[hkls.index(settings.target)], settings.tilt, settings.voltage, lock='Y')
        settings = replace(settings, tilt=tuple(map(float, tilt)))

    if any(v is not None for v in mistilt) or 'tilt_mrad' in recipe or recipe.get('exact_bragg'):
        reference = settings.tilt
        offset = tuple(0.0 if v is None else v for v in mistilt)
        effective = tuple(v + d if d else v for v, d in zip(reference, offset))
        lower, upper = TILT_INPUT_RANGE_MRAD
        if (effective != reference or 'tilt_mrad' in recipe or recipe.get('exact_bragg')) and not all(
            lower <= v <= upper for v in effective
        ):
            raise ValueError(f'Effective tilt x and y must be within the GUI range of {lower:g} to {upper:g} mrad')
        settings = replace(settings, tilt=effective)
        overrides['mistilt_mrad'] = {
            'reference_tilt_mrad': reference,
            'requested_offset_mrad': offset,
            'effective_tilt_mrad': effective,
        }
    return settings, overrides


def _replay_sources(record):
    import numpy as np

    from emcd_sim.gui.project_io import rerun_reason, source_status

    reason = rerun_reason(record)
    if reason:
        raise ValueError(reason)
    sources = source_status(record)
    energy = record['spectra']['energy_ev']
    if any(not np.array_equal(method['spectra']['energy_ev'], energy)
           for method in record['methods'].values()):
        raise ValueError('The saved methods use different energy grids. Replay their original separate calculations.')
    return sources, energy


def _recalculate(record, *, recipe=None, thickness_nm=None, mistilt=(None, None)):
    from emcd_sim.crystal_geometry.structure import restore_structure
    from emcd_sim.magnetic_sites.site_groups import validate_site_rows

    sources, energy = _replay_sources(record)
    structure = restore_structure(record['structure_snapshot'])
    if 'cif' in sources:
        structure = replace(structure, source=sources['cif']['path'])
    settings, cfg = record['settings'], record['config']
    if cfg.model == 'multisite':
        state = record['configuration']
        rows = [
            (row['group_id'], row['element'], row['indices'], row['magnetization'],
             replace(row['mdff_reference'], source=sources['group:'+row['group_id']]['path']))
            for row in state['group_records'] if row.get('enabled', True)
        ]
        sites = validate_site_rows(structure.atoms, rows)
        provider_inputs = dict(sites=sites, energy_windows=state['energy_windows'],
                               reverse_magnetization=state['reverse_magnetization'])
    else:
        source = sources.get('xmcd') or sources.get('mdff')
        if source:
            cfg = replace(cfg, source=source['path'], source_sha256=source['sha256'])
        provider_inputs = {}
    return _calculate_with_overrides(structure, settings, cfg, recipe or {}, thickness_nm, mistilt,
                                     energy_ev=energy, **provider_inputs)


def _calculate_with_overrides(structure, settings, cfg, recipe, thickness_nm, mistilt, **inputs):
    from emcd_sim.forward_pipeline import calculate

    settings, overrides = _effective_settings(structure, settings, cfg, recipe, thickness_nm, mistilt)
    fresh = calculate(structure, settings, cfg, **inputs)
    if overrides:
        for result in (fresh, *fresh['methods'].values()):
            metadata = result['metadata']
            metadata['replay_overrides'] = dict(overrides)
            if 'mistilt_mrad' in overrides:
                metadata['replay_overrides']['mistilt_mrad'] = dict(
                    overrides['mistilt_mrad'], s_g_cycles_per_angstrom=metadata['s_target'])
    return fresh


def _new_output(output, manifest=None):
    output = output.expanduser()
    if output.exists() or output.is_symlink():
        raise FileExistsError(f'Output already exists: {output.absolute()}. Choose a new directory.')
    output = output.resolve()
    if manifest is not None and output.is_relative_to(manifest.parent):
        raise ValueError('Choose an output directory outside the input calculation folder.')
    return output


def _export_input(project, output):
    from emcd_sim.gui.project_io import load_project
    from .yaml_export import export_multisite

    manifest = _calculation_manifest(project)
    output = _new_output(output, manifest)
    record = load_project(manifest)
    sources, energy = _replay_sources(record)
    print(f'Exported standalone input to {export_multisite(record, sources, energy, output)}')


def _run(project, output, *, thickness_nm=None, mistilt=(None, None)):
    from emcd_sim.gui.project_io import load_project, save_project

    path = project.expanduser().resolve()
    document = _read_yaml(path)
    standalone = document is not None and 'project' not in document
    if standalone:
        output = _new_output(output)
    else:
        manifest, recipe = _replay_input(path, document)
        output = _new_output(output, manifest)
    if standalone:
        from .yaml_input import standalone_inputs

        structure, settings, cfg, geometry, inputs = standalone_inputs(path, document)
        fresh = _calculate_with_overrides(structure, settings, cfg, _geometry_options(geometry),
                                          thickness_nm, mistilt, **inputs)
    else:
        fresh = _recalculate(load_project(manifest), recipe=recipe, thickness_nm=thickness_nm, mistilt=mistilt)
    saved = save_project(fresh, output)
    settings = fresh['settings']
    methods = ', '.join(fresh['methods'])
    samples = len(fresh['spectra']['energy_ev'])
    operation = 'calculation' if standalone else 'replay'
    print(f"Completed {fresh['config'].channeling_model}-channeling {operation} ({methods}) at "
          f'{settings.voltage:g} kV, {settings.thickness:g} nm, with {samples} energy samples.')
    if thickness_nm is not None:
        thickness = fresh['metadata']['replay_overrides']['thickness_nm']
        print(f"Thickness override: {thickness['original']:g} nm from input, {thickness['effective']:g} nm used.")
    tilt = fresh['metadata'].get('replay_overrides', {}).get('mistilt_mrad')
    if tilt is not None:
        x, y = tilt['effective_tilt_mrad']
        print(f"Effective tilt ({x:.12g}, {y:.12g}) mrad; s_g={tilt['s_g_cycles_per_angstrom']:.6g} inverse angstrom.")
    print(f'Saved calculation to {saved}')


def main(argv=None):
    parser = argparse.ArgumentParser(prog='emcd-sim', description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    run = commands.add_parser('run', help='Run a saved calculation or a YAML input without Qt')
    run.add_argument('project', type=Path,
                     help='Saved calculation project.json, project-backed YAML recipe, or standalone YAML')
    run.add_argument('--thickness-nm', type=_parse_thickness_nm,
                     help='Override the saved thickness within the same range as the GUI')
    run.add_argument('--mistilt-x-mrad', type=_parse_mistilt_mrad, help='Signed offset along GUI tilt X')
    run.add_argument('--mistilt-y-mrad', type=_parse_mistilt_mrad, help='Signed offset along GUI tilt Y')
    run.add_argument('--output', type=Path, required=True, help='New directory for the complete saved result')
    export = commands.add_parser('export-input', help='Export a saved multisite calculation as standalone YAML and inputs')
    export.add_argument('project', type=Path, help='Saved multisite calculation project.json')
    export.add_argument('--output', type=Path, required=True, help='New directory for the portable input files')
    args = parser.parse_args(argv)
    operation = 'export' if args.command == 'export-input' else 'replay'
    try:
        if args.command == 'export-input':
            _export_input(args.project, args.output)
        else:
            _run(args.project, args.output, thickness_nm=args.thickness_nm,
                 mistilt=(args.mistilt_x_mrad, args.mistilt_y_mrad))
    except KeyboardInterrupt:
        print(f'EMCD-Sim {operation} cancelled.', file=sys.stderr)
        return 130
    except Exception as exc:
        print(f'EMCD-Sim could not {operation} {args.project}: {exc}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
