"""Shared presentation-import guard for headless subprocess tests."""

_PRESENTATION = {
    'app', 'atomic_editor', 'calculation_comparison', 'calculation_controls',
    'calculation_worker', 'compare_results', 'compute_resources', 'group_mdff', 'group_mdff_controls',
    'imported_tensor_ui', 'manual_l23_editor', 'mdff_usability', 'mdff_workspace',
    'normalization_controls', 'numerical_settings',
    'parameter_wheel', 'prb_controls', 'project_session', 'provider_ui',
    'responsive', 'results', 'results_browser', 'result_presentation',
    'saved_atomic_ui', 'site_group_editor', 'structure_viewer',
    'tensor_spectrum_preview', 'xmcd_preview',
}


def is_presentation_import(name):
    return (name.split('.')[0] in {'PySide6', 'PySide2', 'PyQt6', 'PyQt5'}
            or (name.startswith('matplotlib.backends.') and 'qt' in name.lower())
            or any(name == 'emcd_sim.gui.' + module
                   or name.startswith('emcd_sim.gui.' + module + '.')
                   for module in _PRESENTATION))
