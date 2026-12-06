"""Relocate dependencies of identified archived GUI references, not their math.

The energy-schedule, pre-feature Ni, Part 1C and released-controls tests execute
recorded Git source. Removed production import names must not force us to keep
obsolete APIs. Bind the old names only inside those reference namespaces; keep
all numerical statements and immutable source evidence unchanged.
"""
import ast


def relocate_reference_imports(source, package='emcd_sim.gui'):
    routes={
        'ForwardSettings':('emcd_sim.forward_settings','NiForwardSettings'),
        'DEFAULT_SOURCE':('emcd_sim.forward_settings','DEFAULT_NI_SOURCE'),
        'inspect_source':('emcd_sim.xmcd_source','inspect_xmcd_source'),
        'calculate':('emcd_sim.forward_pipeline','calculate'),
        'metrics':('emcd_sim.forward_results','selected_edge_metrics'),
        'export_result':('emcd_sim.gui.result_export','export_result'),
        'Cancelled':('emcd_sim.cancellation','Cancelled'),
        'material_reason':('emcd_sim.historical_ni','material_reason'),
        'tensors':('emcd_sim.historical_ni','tensors'),
        'energy_grid':('emcd_sim.historical_ni','energy_grid'),
        'axis_rotation':('emcd_sim.mdff_orientation','axis_rotation'),
    }
    source=source.decode('utf-8-sig') if isinstance(source,bytes) else source
    positions=[0]
    for line in source.splitlines(keepends=True):positions.append(positions[-1]+len(line))
    edits=[]
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node,ast.ImportFrom):continue
        groups={};changed=False
        for item in node.names:
            target=None;name=item.name
            if node.module in ('multislice_double_channeling','emcd_sim.multislice_double_channeling') and item.name=='ProjectedNiFFT':
                target,name='emcd_sim.multislice_double_channeling','ProjectedFFT';changed=True
            elif node.module in ('single_channeling_tensor','emcd_sim.single_channeling_tensor') and item.name=='fcc_site_phase_matrix':
                target,name='emcd_sim.single_channeling_tensor','historical_ni_site_phase_matrix';changed=True
            elif node.module in ('ni_017_geometry','emcd_sim.ni_017_geometry') and item.name=='Ni017Geometry':
                target='legacy_geometry';changed=True
            elif node.module in ('emcd_forward','emcd_sim.gui.emcd_forward'):
                target,name=routes[item.name];changed=True
            elif node.module in ('generalized_forward','emcd_sim.gui.generalized_forward',
                                 'material_inputs','emcd_sim.gui.material_inputs'):
                target=('emcd_sim.material_inputs' if item.name in ('ImportedSettings','ProviderSettings')
                        else 'emcd_sim.mdff_providers');changed=True
            elif node.module in ('provider_preparation','emcd_sim.gui.provider_preparation',
                                 'provider_direction','emcd_sim.gui.provider_direction'):
                target='emcd_sim.mdff_providers';changed=True
            elif node.module in ('project_io','emcd_sim.gui.project_io') and item.name in (
                    'structure_snapshot','restore_structure','structures_match'):
                target='emcd_sim.structure_geometry';changed=True
            elif node.module in ('forward_results','emcd_sim.gui.forward_results') and item.name in ('export_result','export_method_result'):
                target='emcd_sim.gui.result_export';changed=True
            elif node.module in ('results','emcd_sim.gui.results') and item.name=='method_result':
                target='emcd_sim.forward_results';changed=True
            elif node.module in ('results','emcd_sim.gui.results') and item.name in (
                    'mdff_label','geometry_description','spectral_coverage_label','draw_maps',
                    '_draw_eels_diagnostics','draw_eels','draw_component_maps','draw_diffraction',
                    'draw_comparison','_single_comparison_text','comparison_text'):
                target='emcd_sim.gui.result_presentation';changed=True
            elif node.module in ('multisite_export','emcd_sim.gui.multisite_export'):
                target='emcd_sim.gui.multisite_results' if item.name=='DEFINITIONS' else 'emcd_sim.gui.result_export';changed=True
            elif node.module in ('multisite_results_controls','emcd_sim.gui.multisite_results_controls'):
                target='emcd_sim.gui.result_presentation';changed=True
            elif node.module in ('multisite_results','emcd_sim.gui.multisite_results') and item.name=='draw_totals':
                target,name='emcd_sim.gui.result_presentation','draw_multisite_panel';changed=True
            elif node.module in ('propagation','emcd_sim.gui.propagation') and item.name=='export_comparison':
                target='emcd_sim.gui.result_export';changed=True
            elif node.module in ('forward_results','emcd_sim.gui.forward_results') and item.name in ('assemble_forward_result','selected_edge_metrics','method_result'):
                target='emcd_sim.forward_results';changed=True
            elif node.module in ('xmcd_source','emcd_sim.gui.xmcd_source') and item.name=='inspect_xmcd_source':
                target='emcd_sim.xmcd_source';changed=True
            elif node.module in ('runtime','emcd_sim.gui.runtime') and item.name in ('LABEL','PHYSICS_CONVENTION','result_convention_status','resource_root','reference_source','build_info'):
                target='emcd_sim.provenance';changed=True
            elif node.module in ('prb_benchmark','emcd_sim.gui.prb_benchmark') and item.name in ('DEFINITION','relative_dichroism_percent','benchmark_spectra'):
                target='emcd_sim.detector_signals';changed=True
            elif node.module in ('signal_normalization','emcd_sim.gui.signal_normalization') and item.name in ('POLICY','EELS_FLOOR','scale95','divide_percent'):
                target='emcd_sim.detector_signals';changed=True
            elif node.module in ('forward_settings','emcd_sim.gui.forward_settings'):
                target='emcd_sim.forward_settings';changed=True
            elif node.module in ('parallel_resources','emcd_sim.gui.parallel_resources') and item.name!='preview_text':
                target='emcd_sim.parallel_resources';changed=True
            elif node.module in ('hardware_resources','emcd_sim.gui.hardware_resources'):
                target='emcd_sim.hardware_resources';changed=True
            elif node.module in ('memory_budget','emcd_sim.gui.memory_budget','gui.memory_budget'):
                target='emcd_sim.memory_budget';changed=True
            elif node.module=='forward_pipeline' and item.name=='calculate_prepared':
                target,name='emcd_sim.forward_pipeline','_calculate_uniform_prepared';changed=True
            elif node.module=='channeling' and item.name=='contract':
                target,name='emcd_sim.channeling','calculate_detector_signals';changed=True
            elif node.module in ('geometry','emcd_sim.gui.geometry','emcd_sim.structure_geometry') and item.name=='Settings':
                target,name='emcd_sim.study_presets','nickel_geometry_settings';changed=True
            elif node.module in ('geometry','emcd_sim.gui.geometry') and item.name in ('Structure','Settings','orientation','geometry','elastic_model','excitation','za_from_tilt','tilt_from_za','align_bragg','structure_snapshot','restore_structure','structures_match','projected_geometry_from_oriented_crystal'):
                target='emcd_sim.structure_geometry';changed=True
            elif node.module in ('propagation','emcd_sim.gui.propagation') and item.name in ('projected_geometry_for','projected_geometry_from_oriented_crystal'):
                target,name='emcd_sim.structure_geometry','projected_geometry_from_oriented_crystal';changed=True
            elif node.module in ('propagation','emcd_sim.gui.propagation') and item.name=='propagate':
                target='emcd_sim.channeling';changed=True
            elif node.module in ('propagation','emcd_sim.gui.propagation'):
                target='emcd_sim.propagation';changed=True
            elif node.module in ('channeling','emcd_sim.gui.channeling'):
                target='emcd_sim.channeling';changed=True
            elif node.module in ('multisite_integration','emcd_sim.gui.multisite_integration'):
                target='emcd_sim.multisite_integration';changed=True
            elif node.module in ('forward_pipeline','emcd_sim.gui.forward_pipeline'):
                target='emcd_sim.forward_pipeline';changed=True
            elif (node.module in ('emcd_sim.gui','gui') or (node.module is None and node.level==1)) and item.name in ('propagation','channeling','multisite_integration','forward_pipeline'):
                target='emcd_sim';changed=True
            if target is None:target='.'*node.level+(node.module or '')
            binding=item.asname or item.name
            groups.setdefault(target,[]).append(name+(' as '+binding if name!=binding else ''))
        if changed:
            indent=' '*node.col_offset
            value=('\n'+indent).join('from '+module+' import '+', '.join(names) for module,names in groups.items())
            edits.append((positions[node.lineno-1]+node.col_offset,positions[node.end_lineno-1]+node.end_col_offset,value))
    for begin,end,value in sorted(edits,reverse=True):source=source[:begin]+value+source[end:]
    return relocate_physics_imports(source, package)


# Only used when executing an explicitly archived reference. No module is
# registered under a removed production import name.
_MOVED_PHYSICS = {
    'crystal': 'crystal_geometry.lattice',
    'crystallography': 'crystal_geometry.orientation',
    'structure_geometry': 'crystal_geometry.structure',
    'projected_geometry': 'crystal_geometry.projected_cell',
    'geometry': 'crystal_geometry.electron_beam',
    'crystallographic_sites': 'magnetic_sites.symmetry_groups',
    'ionization_sites': 'magnetic_sites.active_atoms',
    'multisite': 'magnetic_sites.site_groups',
    'mdff_orientation': 'magnetic_sites.moment_directions',
    'elastic': 'elastic_propagation.beam_basis',
    'scattering': 'elastic_propagation.potentials',
    'elastic_providers': 'elastic_propagation.factor_providers',
    'adaptive_scattering': 'elastic_propagation.adaptive_factors',
    'legacy_atomic_factors': 'elastic_propagation.tabulated_factors',
    'physical_elastic': 'elastic_propagation.bloch_wave',
    'projected_potential': 'elastic_propagation.projected_potential',
    'multislice_double_channeling': 'elastic_propagation.multislice_fft',
    'channeling': 'elastic_propagation.dispatch',
    'propagation': 'elastic_propagation.sampling_plan',
    'atomic_dipole': 'inelastic_transitions.atomic_dipoles',
    'atomic_ionization': 'inelastic_transitions.atomic_model',
    'generalized_xmcd': 'inelastic_transitions.declared_xmcd',
    'imported_mdff': 'inelastic_transitions.imported_tensor',
    'manual_l23': 'inelastic_transitions.manual_tensor',
    'mdff_edges': 'inelastic_transitions.edge_sampling',
    'mdff_providers': 'inelastic_transitions.source_providers',
    'mdff_tensor': 'inelastic_transitions.tensors',
    'wien2k_source_audit': 'inelastic_transitions.wien2k_audit',
    'wien2k_xmcd': 'inelastic_transitions.wien2k_xmcd',
    'xmcd_effective_mdff': 'inelastic_transitions.xmcd_constrained',
    'xmcd_source': 'inelastic_transitions.wien2k_xmcd',
    'double_channeling': 'inelastic_transitions.bloch_double_channeling',
    'single_channeling_tensor': 'inelastic_transitions.single_channeling',
    'multisite_double_channeling': 'inelastic_transitions.group_double_channeling',
    'multisite_single_channeling': 'inelastic_transitions.group_single_channeling',
    'multisite_spectrum': 'inelastic_transitions.site_energy_windows',
    'multisite_integration': 'inelastic_transitions.group_integration',
    'detector_signals': 'detector_response.signals',
    'emcd_angular_plots': 'detector_response.angular_maps',
    'forward_results': 'detector_response.results',
    'simulation': 'detector_response.result_types',
    'material_inputs': 'forward_settings',
    'gui.forward_pipeline': 'forward_pipeline',
    'gui.memory_budget': 'memory_budget',
}
_APERTURES = {'VirtualDetector','validate_detector_integration','_circle_pixel_weights'}
_REVIEW_REFERENCE_MODULES = {
    'benchmark': 'benchmarks.ni_geometry',
    'mirror_parity': 'scripts.mirror_parity',
    'multislice_reference': 'fft_reference',
}
_REVIEW_REFERENCE_SYMBOLS = {
    ('multislice_reference', 'coherence_from_amplitudes'): 'emcd_sim.elastic_propagation.beam_basis',
    ('multislice_reference', 'complex_wave_diagnostics'): 'emcd_sim.elastic_propagation.sampling_plan',
    ('physical_elastic', 'bragg_tilt_mrad'): 'fft_reference',
    ('multislice_double_channeling', 'forward_event_amplitudes'): 'fft_reference',
}


def relocate_physics_imports(source, package='emcd_sim'):
    """Rebind imports of reviewed old source to the present calculation owners."""
    source=source.decode('utf-8-sig') if isinstance(source,bytes) else source
    raw=source.encode('utf-8');positions=[0]
    for line in raw.splitlines(keepends=True):positions.append(positions[-1]+len(line))
    edits=[]
    for node in ast.walk(ast.parse(source)):
        if isinstance(node,ast.ImportFrom):
            mod=node.module or ''
            if node.level:
                parts=package.split('.')
                owner='.'.join(parts[:len(parts)-node.level+1]+([mod] if mod else []))
            else:owner=mod
            groups={};module_imports=[];changed=False
            for item in node.names:
                target,name=owner,item.name
                old=owner.removeprefix('emcd_sim.')
                reference=_REVIEW_REFERENCE_SYMBOLS.get((old,name),_REVIEW_REFERENCE_MODULES.get(old))
                if owner.startswith('emcd_sim.') and reference:
                    target=reference
                    changed=True
                elif owner.startswith('emcd_sim.') and old in _MOVED_PHYSICS:
                    new=_MOVED_PHYSICS[old]
                    if old=='geometry' and name in _APERTURES:new='detector_response.apertures'
                    target='emcd_sim.'+new
                    changed=True
                elif owner in ('emcd_sim','emcd_sim.gui'):
                    key=('gui.' if owner.endswith('.gui') else '')+name
                    if key in _REVIEW_REFERENCE_MODULES:
                        module_imports.append('import '+_REVIEW_REFERENCE_MODULES[key]+' as '+(item.asname or name))
                        changed=True
                        continue
                    elif key in _MOVED_PHYSICS:
                        target,name=('emcd_sim.'+_MOVED_PHYSICS[key]).rsplit('.',1);changed=True
                if owner in ('emcd_sim.xmcd_postedge_normalization','emcd_sim.emcd_angular_plots','emcd_sim.postedge_emcd_maps'):
                    # Old assembly still uses the old signature.
                    target=_historical_postprocessing(owner.rsplit('.',1)[1])
                    name=item.name;changed=True
                if not target:target='.'*node.level+mod
                binding=item.asname or item.name
                groups.setdefault(target,[]).append(name+(' as '+binding if name!=binding else ''))
            if not changed:continue
            value=('\n'+' '*node.col_offset).join(
                module_imports+['from '+m+' import '+', '.join(v) for m,v in groups.items()])
        elif isinstance(node,ast.Import):
            names=[]
            for item in node.names:
                name=item.name;old=name.removeprefix('emcd_sim.')
                if name.startswith('emcd_sim.') and old in _REVIEW_REFERENCE_MODULES:
                    assert item.asname,'An archived module import needs an explicit local binding'
                    name=_REVIEW_REFERENCE_MODULES[old]
                elif name.startswith('emcd_sim.') and old in _MOVED_PHYSICS:
                    assert item.asname,'An archived module import needs an explicit local binding'
                    name='emcd_sim.'+_MOVED_PHYSICS[old]
                names.append(name+(' as '+item.asname if item.asname else ''))
            value='import '+', '.join(names)
        else:continue
        edits.append((positions[node.lineno-1]+node.col_offset,positions[node.end_lineno-1]+node.end_col_offset,value.encode('utf-8')))
    for begin,end,value in sorted(edits,reverse=True):raw=raw[:begin]+value+raw[end:]
    return raw.decode('utf-8')


def _historical_postprocessing(name):
    import subprocess
    import sys
    import types
    if name=='postedge_emcd_maps':name='emcd_angular_plots'
    module_name='_emcd_test_history_'+name
    if module_name not in sys.modules:
        revision='b6bdb0c8d0169d12a5e75cdf18987fea4a63ea57'
        path='src/emcd_sim/'+name+'.py'
        raw=subprocess.check_output(['git','show',revision+':'+path],timeout=15)
        module=types.ModuleType(module_name)
        sys.modules[module_name]=module
        try:exec(compile(raw,revision+':'+path,'exec'),module.__dict__)
        except BaseException:
            del sys.modules[module_name];raise
    return module_name
