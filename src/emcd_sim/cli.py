"""Headless replay of a saved, specific EMCD calculation."""
import argparse
from dataclasses import replace
import json
from pathlib import Path
import sys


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


def _recalculate(record, *, thickness_nm=None):
    import numpy as np

    from emcd_sim.crystal_geometry.structure import restore_structure
    from emcd_sim.forward_pipeline import calculate
    from emcd_sim.gui.project_io import rerun_reason, source_status
    from emcd_sim.magnetic_sites.site_groups import validate_site_rows

    reason = rerun_reason(record)
    if reason:
        raise ValueError(reason)
    sources = source_status(record)
    structure = restore_structure(record['structure_snapshot'])
    if 'cif' in sources:
        structure = replace(structure, source=sources['cif']['path'])
    settings, cfg = record['settings'], record['config']
    original_thickness = settings.thickness
    if thickness_nm is not None:
        settings = replace(settings, thickness=thickness_nm)
    energy = record['spectra']['energy_ev']
    if any(not np.array_equal(method['spectra']['energy_ev'], energy)
           for method in record['methods'].values()):
        raise ValueError('The saved methods use different energy grids. Replay their original separate calculations.')
    if cfg.model == 'multisite':
        state = record['configuration']
        rows = [
            (row['group_id'], row['element'], row['indices'], row['magnetization'],
             replace(row['mdff_reference'], source=sources['group:'+row['group_id']]['path']))
            for row in state['group_records'] if row.get('enabled', True)
        ]
        sites = validate_site_rows(structure.atoms, rows)
        fresh = calculate(structure, settings, cfg, sites=sites, energy_ev=energy,
                          energy_windows=state['energy_windows'],
                          reverse_magnetization=state['reverse_magnetization'])
    else:
        source = sources.get('xmcd') or sources.get('mdff')
        if source:
            cfg = replace(cfg, source=source['path'], source_sha256=source['sha256'])
        fresh = calculate(structure, settings, cfg, energy_ev=energy)
    if thickness_nm is not None:
        for result in (fresh, *fresh['methods'].values()):
            result['metadata']['replay_overrides'] = {
                'thickness_nm': {'original': original_thickness, 'effective': settings.thickness},
            }
    return fresh


def _run(project, output, *, thickness_nm=None):
    from emcd_sim.gui.project_io import load_project, save_project

    manifest = _calculation_manifest(project)
    output = output.expanduser()
    if output.exists() or output.is_symlink():
        raise FileExistsError(f'Output already exists: {output.absolute()}. Choose a new directory.')
    output = output.resolve()
    if output.is_relative_to(manifest.parent):
        raise ValueError('Choose an output directory outside the input calculation folder.')
    fresh = _recalculate(load_project(manifest), thickness_nm=thickness_nm)
    saved = save_project(fresh, output)
    settings = fresh['settings']
    methods = ', '.join(fresh['methods'])
    samples = len(fresh['spectra']['energy_ev'])
    print(f"Completed {fresh['config'].channeling_model}-channeling replay ({methods}) at "
          f'{settings.voltage:g} kV, {settings.thickness:g} nm, with {samples} energy samples.')
    if thickness_nm is not None:
        thickness = fresh['metadata']['replay_overrides']['thickness_nm']
        print(f"Thickness override: {thickness['original']:g} nm saved, {thickness['effective']:g} nm used.")
    print(f'Saved calculation to {saved}')


def main(argv=None):
    parser = argparse.ArgumentParser(prog='emcd-sim', description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    run = commands.add_parser('run', help='Recalculate a saved calculation without Qt')
    run.add_argument('project', type=Path, help='Saved calculation project.json, including calculations/<id>/project.json')
    run.add_argument('--thickness-nm', type=_parse_thickness_nm,
                     help='Override the saved thickness within the same range as the GUI')
    run.add_argument('--output', type=Path, required=True, help='New directory for the complete saved result')
    args = parser.parse_args(argv)
    try:
        _run(args.project, args.output, thickness_nm=args.thickness_nm)
    except KeyboardInterrupt:
        print('EMCD-Sim replay cancelled.', file=sys.stderr)
        return 130
    except Exception as exc:
        print(f'EMCD-Sim could not replay {args.project}: {exc}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
