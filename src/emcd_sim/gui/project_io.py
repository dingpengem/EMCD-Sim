"""Versioned, checksummed project folders and read-only Stage B/C import.

Saved arrays are reconstructed independently of external sources. An optional
run-input snapshot uses the existing configuration loader to validate source
declarations; missing sources remain identifiable without blocking result
viewing. Neither path starts elastic propagation or a numerical preview.
"""
from functools import partial
from dataclasses import asdict
from pathlib import Path
from types import SimpleNamespace
from datetime import datetime,timezone
import hashlib,json,os,shutil,uuid,zipfile,time
import numpy as np
from emcd_sim.crystal_geometry.structure import Settings, excitation
from emcd_sim.crystal_geometry import structure as structure_data
from emcd_sim.forward_settings import ForwardSettings, NiForwardSettings
from ..cancellation import Cancelled
from ..historical_ni import NiLocalConfig
from emcd_sim.detector_response.apertures import VirtualDetector

SCHEMA=1
ARRAY_FILES=('angular_maps.npz','virtual_detector_eels.npz','diffraction_pattern.npz')


def progress_checkpoint(stage,*,cancelled,progress):
    """Check project-file cancellation before reporting the next I/O stage."""
    if cancelled():raise Cancelled()
    progress(stage)


def sha256(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()


def settings_from_dict(value,*,historical_ni=True):
    """Decode old omitted Ni geometry only in the historical loading context."""
    d={k:tuple(v) if k in ('zone','target','tilt') else v for k,v in value.items()}
    if historical_ni:
        from emcd_sim.study_presets import nickel_geometry_settings
        d.setdefault('elastic_provider','nickel-lobato-2014')
        return nickel_geometry_settings(**d)
    return Settings(**d)


def save_elastic_project(result,path):
    """Write a new, checksummed elastic-only folder; never overwrite a project."""
    root=Path(path).resolve();root.mkdir(parents=True,exist_ok=False)
    fields=('beam_hkl','g','s','depth_nm','amplitudes','intensity','frame')
    np.savez_compressed(root/'diffraction_pattern.npz',**{k:result[k] for k in fields})
    metadata={k:result[k] for k in ('settings','source','source_sha256','structure_description',
        'structure_snapshot','model','elastic_provider','systematic_row')}
    _json(root/'metadata.json',metadata)
    _json(root/'elastic_project.json',dict(schema_version=1,kind='elastic-only',complete=True,
        files={name:sha256(root/name) for name in ('metadata.json','diffraction_pattern.npz')}))


def load_elastic_project(path):
    """Load saved elastic arrays read-only; no factor, geometry or solver call."""
    root=Path(path).resolve()
    manifest=json.loads((root/'elastic_project.json').read_text(encoding='utf-8'))
    if manifest.get('schema_version')!=1 or manifest.get('kind')!='elastic-only' or manifest.get('complete') is not True:
        raise ValueError('Invalid elastic project manifest')
    if set(manifest.get('files',{}))!={'metadata.json','diffraction_pattern.npz'}:
        raise ValueError('Incomplete elastic project manifest')
    for name,digest in manifest['files'].items():
        if sha256(root/name)!=digest:raise ValueError('Elastic project checksum mismatch: '+name)
    result=json.loads((root/'metadata.json').read_text(encoding='utf-8'))
    arrays=_read_npz(root/'diffraction_pattern.npz')
    if set(arrays)!={'beam_hkl','g','s','depth_nm','amplitudes','intensity','frame'}:
        raise ValueError('Incomplete elastic arrays')
    n=len(arrays['beam_hkl']);depth=len(arrays['depth_nm'])
    if (arrays['beam_hkl'].shape!=(n,3) or arrays['g'].shape!=(n,2)
            or arrays['amplitudes'].shape!=(depth,n) or arrays['intensity'].shape!=(n,)
            or arrays['s'].shape!=(n,) or arrays['frame'].shape!=(3,3)
            or any(not np.isfinite(a).all() for a in arrays.values())):
        raise ValueError('Invalid saved elastic array shapes or values')
    result.update(arrays);result['read_only_saved']=True
    return result


def retired_processing_reason(mdff, metadata):
    """A saved request for retired processing may be viewed but never rerun."""
    if not isinstance(mdff,dict) or not mdff.get('correction'):
        return ''
    revision=metadata.get('software_commit')
    if not isinstance(revision,str) or not 7<=len(revision)<=40 or any(c not in '0123456789abcdef' for c in revision):
        revision=None
    return ('The saved run used retired XMCD post-edge scaling. Saved arrays are unchanged. '
            + (f'Use its recorded Git revision {revision} to reproduce it.'
               if revision else 'Use the original release or Git revision to reproduce it.'))


def config_from_dict(value):
    d=dict(value)
    # These keys occur in old project JSON only. The readers retain the
    # original record separately and mark an enabled request as view-only.
    d.pop('correction',None)
    d.pop('window',None)
    declared=d.get('model') in ('multisite','imported') or 'provider_schema' in d
    if not declared and any(k in d for k in ('provider_declaration','ionizing_element','site_indices','selected_edges')):
        raise ValueError('Declared MDFF settings require their provider schema/model')
    historical=not declared and d.get('model','xmcd') in ('xmcd','atomic') and ('atomic' not in d or d['atomic'] is not None)
    if isinstance(d.get('atomic'),dict):d['atomic']=NiLocalConfig(**d['atomic'])
    elif historical:d['atomic']=NiLocalConfig()
    else:d.setdefault('atomic',None)
    # Saved Local full spectra used their declared/native grids and full-field
    # evaluation. Preserve those explicit old choices; absent choices use the
    # new uniform/selected defaults. Historical Global full means uniform.
    d.setdefault('energy_sampling','edges' if d.get('energy_scope')=='edges' else
                 'native' if d.get('model')=='multisite' and d.get('energy_scope')=='full' else 'uniform')
    d.setdefault('angular_evaluation','all' if d.get('model')=='multisite' and d.get('angular_maps') else 'selected')
    if historical and d.get('model')=='atomic':
        # Old Atomic schemas may omit redundant selected-energy fields. Only
        # absent keys inherit their saved atomic peaks; explicit values survive.
        d.setdefault('l3',d['atomic'].l3_ev);d.setdefault('l2',d['atomic'].l2_ev)
    for k in ('magnetization','centers','fft_generators'):
        if k in d and d[k] is not None:d[k]=tuple(tuple(v) if isinstance(v,list) else v for v in d[k])
    if d.get('model')=='multisite':
        from emcd_sim.forward_settings import MultiSiteForwardSettings
        d['selected_edges']=tuple(tuple(v) for v in d.get('selected_edges',()))
        return MultiSiteForwardSettings(**d)
    if d.get('model')=='imported' or 'provider_schema' in d:
        from emcd_sim.forward_settings import ImportedSettings, ProviderSettings
        if d.get('site_indices') is not None:d['site_indices']=tuple(d['site_indices'])
        if d.get('selected_edges') is not None:d['selected_edges']=tuple(tuple(v) for v in d.get('selected_edges',()))
        if 'provider_schema' in d:
            if d['provider_schema']!=1:raise ValueError('Unsupported MDFF provider configuration schema')
            return ProviderSettings(**d)
        return ImportedSettings(**d)
    if historical:return NiForwardSettings(**d)
    if d.get('model') not in ('xmcd','atomic'):
        raise ValueError('Unsupported or missing MDFF configuration model')
    return ForwardSettings(**d)


class SavedCrystal:
    def __init__(self,metadata,snapshot):
        self.positions={tuple(h):np.r_[g,0.] for h,g in zip(metadata['beam_hkl'],metadata['g'])}
        R=np.asarray(metadata['frame'])
        self.lattice_angstrom=np.asarray(snapshot['lattice_angstrom'])@R.T if snapshot else None
        self.fractional_positions=np.asarray(snapshot['fractional_positions']) if snapshot else None
        self.species=tuple(snapshot['species']) if snapshot else ()
    def g_vector(self,hkl):
        try:return self.positions[tuple(hkl)].copy()
        except KeyError as exc:raise ValueError('Reflection absent from saved diffraction context') from exc


def plotting_model(meta,snapshot,cfg=None):
    cfg=cfg or config_from_dict(meta['mdff']);settings=settings_from_dict(meta['settings'],historical_ni=type(cfg) is NiForwardSettings)
    elastic=SimpleNamespace(crystal=SavedCrystal(meta,snapshot),beams=SimpleNamespace(hkl=tuple(tuple(h) for h in meta['beam_hkl'])),
        reciprocal_vectors_xy=np.asarray(meta['g']),microscope=SimpleNamespace(incident_k_xy=-np.asarray(meta['za_q']),acceleration_kv=settings.voltage,tilt_mrad_xy=settings.tilt))
    return SimpleNamespace(elastic=elastic,detectors={k:VirtualDetector(tuple(p),cfg.radius) for k,p in zip(('A','B'),cfg.centers)},chiral_groups=None)


def pack_arrays(result):
    methods=result.get('methods',{result.get('method','bloch'):result});labels=list(methods)
    angular=dict(qx=result['qx'],qy=result['qy'],method_labels=np.asarray(labels))
    meta=result['metadata']
    spectra=dict(method_labels=np.asarray(labels),channeling_model=np.array(result['config'].channeling_model));diffraction=dict(method_labels=np.asarray(labels),depth_nm=result['depth_nm'],beam_hkl=np.asarray(meta['beam_hkl']),g=np.asarray(meta['g']),frame=np.asarray(meta['frame']),
        excitation_errors_inv_angstrom=excitation(np.asarray(meta['g']),result['settings'].tilt,result['settings'].voltage),zone_axis_q=np.asarray(meta['za_q']),transmitted_q=np.asarray(meta['transmitted_q']))
    for name,r in methods.items():
        if r['config'].model=='multisite':
            from .multisite_project import pack_method
            pack_method(name,r,angular,spectra)
            angular[name+'__coherence']=r['coherence'];diffraction[name+'__amplitudes']=r['amplitudes']
            continue
        angular.update({name+'__'+edge+'__'+k:v for edge,m in r['maps'].items() for k,v in m.items()})
        angular[name+'__coherence']=r['coherence']
        from emcd_sim.detector_response.signals import benchmark_spectra
        sp=dict(r['spectra'],**benchmark_spectra(r['spectra'])[0])
        spectra.update({name+'__'+k:v for k,v in sp.items()})
        diffraction[name+'__amplitudes']=r['amplitudes']
    angular.update({'weight_'+k:v for k,v in result['weights'].items()})
    fft=result.get('fft',{})
    for k,v in fft.items():
        if isinstance(v,np.ndarray):diffraction['fft_full__'+k]=v
    # Store the primary arrays once under the explicit method name. Stage C
    # labels/prefixes remain; no duplicated large primary-array copies.
    return dict(zip(ARRAY_FILES,(angular,spectra,diffraction)))


def safe_path(root,name):
    p=(root/name).resolve()
    if p.parent!=root.resolve():raise ValueError('Project filenames must be simple files inside the project directory')
    return p


def _read_npz(path):
    with zipfile.ZipFile(path) as z:
        if sum(i.file_size for i in z.infolist())>1024**3:raise ValueError('Project NPZ exceeds 1 GiB uncompressed array limit')
    with np.load(path,allow_pickle=False) as f:
        arrays={k:f[k] for k in f.files}
    for a in arrays.values():
        if a.dtype.hasobject:raise ValueError('Object arrays are not supported')
        a.setflags(write=False)
    return arrays


def _json(path,value):path.write_text(json.dumps(value,indent=2,allow_nan=False)+'\n',encoding='utf-8')


def portable_mdff_bytes(cfg,source_path,embedded=None):
    """Existing editor-source opt-in; external spectroscopy is not auto-embedded."""
    if cfg.model=='atomic' and getattr(cfg,'provider_schema',None)==1:
        try:raw=Path(source_path).read_bytes()
        except OSError:raw=None
        if raw is None or hashlib.sha256(raw).hexdigest()!=cfg.source_sha256:
            raw=embedded.encode('utf-8') if isinstance(embedded,str) else None
        if raw is not None and hashlib.sha256(raw).hexdigest()==cfg.source_sha256:
            try:managed='\nEMCD_EDITOR_REFERENCE_V1=' in json.loads(raw)['parameters']['source']
            except (ValueError,KeyError,TypeError):managed=False
            if managed:return raw
    elif cfg.model=='imported':
        from emcd_sim.inelastic_transitions.imported_tensor import ImportedMDFF
        source=ImportedMDFF.load(source_path,cfg.source_sha256)
        if (source.metadata.get('manual_constant_editor')==1 or source.metadata.get('manual_constant_pair_editor')==1
                or 'manual_l23_model' in source.metadata):return Path(source_path).read_bytes()
    return None


def save_configuration(configuration,path,*,cancelled=lambda:False,progress=lambda s:None):
    """Save configuration only; see project_configuration for the state interface."""
    from .project_configuration import save_configuration as save
    return save(configuration,path,cancelled=cancelled,progress=progress)


def load_configuration(path,*,cancelled=lambda:False,progress=lambda s:None):
    """Restore configuration without loading result arrays or running propagation."""
    from .project_configuration import load_configuration as load
    return load(path,cancelled=cancelled,progress=progress)


def _rename_folder(source,target,cancelled=lambda:False):
    # Windows indexers/virus scanners can briefly hold a just-closed NPZ or
    # directory. Retry only sharing/access errors, without bypassing access
    # controls; persistent errors still fail and leave the previous project.
    for attempt in range(8):
        if cancelled():raise Cancelled()
        try:return source.rename(target)
        except PermissionError:
            if attempt==7:raise
            time.sleep(.05*(attempt+1))


def save_project(result,path,*,replace_existing=False,cancelled=lambda:False,progress=lambda s:None):
    """Write/validate a sibling temporary folder, then atomically install it.

    Existing folder replacement requires an explicit caller decision. On any
    failure before installation the previous folder is untouched; failed final
    replacement restores the previous folder. Temporary cleanup is scoped.
    """
    root=Path(path).resolve();root.parent.mkdir(parents=True,exist_ok=True)
    if root.exists() and not replace_existing:raise FileExistsError('Save As requires a new folder or explicit replacement approval')
    if root.exists() and not (root/'project.json').exists():raise ValueError('Only an existing EMCD project can be replaced; choose a new project folder')
    # History records already have long UUID names and sit inside the outer
    # project transaction. Do not repeat that name in each staging path.
    temp=root.parent/('.r_'+uuid.uuid4().hex[:12]);backup=root.parent/('.rb_'+uuid.uuid4().hex[:12]);temp.mkdir()
    check=partial(progress_checkpoint,cancelled=cancelled,progress=progress)
    try:
        check('Saving complete numerical arrays');arrays=pack_arrays(result);shapes={}
        for name,values in arrays.items():
            check('Saving '+name);np.savez_compressed(temp/name,**values)
            shapes[name]={k:dict(shape=list(v.shape),dtype=str(v.dtype)) for k,v in values.items()}
        methods=result.get('methods',{result.get('method','bloch'):result})
        snapshot=result.get('structure_snapshot');meta=result['metadata']
        multisite=result['config'].model=='multisite'
        extra={}
        if multisite:
            from .multisite_project import project_metadata,attach_sources
            extra['multisite_results']=project_metadata(result)
        _json(temp/'metadata.json',meta)
        _json(temp/'comparison_metadata.json',dict(method_labels=list(methods),primary_method=result.get('method','bloch'),methods={name:r['metadata'] for name,r in methods.items()},diagnostics=result.get('comparison',{}),**extra))
        if multisite:
            from .project_configuration import _encode_config
            saved_cfg=_encode_config(result['config'])
        else:saved_cfg=asdict(result['config'])
        if retired_processing_reason(meta.get('mdff',{}),meta):
            saved_cfg=meta['mdff']
        _json(temp/'input_parameters.json',dict(settings=asdict(result['settings']),mdff=saved_cfg,structure_snapshot=snapshot))
        _json(temp/'structure.json',snapshot)
        if result.get('display_state') is not None:_json(temp/'display_state.json',result['display_state'])
        from emcd_sim.detector_response.results import selected_edge_metrics
        _json(temp/'validity.json',{name:dict(
            paired_map_valid={edge:'D_raw' in m for edge,m in r['maps'].items()},available_fields={edge:list(m) for edge,m in r['maps'].items()},
            scalar_metric_valid={edge:{key:value is not None for key,value in row.items()} for edge,row in ({} if multisite else selected_edge_metrics(r)).items()}) for name,r in methods.items()})
        if snapshot:
            from ase.io import write
            write(temp/'structure.cif',structure_data.restore_structure(snapshot).atoms,format='cif')
        managed=set(ARRAY_FILES)|{'project.json','metadata.json','comparison_metadata.json','input_parameters.json','structure.json','structure.cif','validity.json','display_state.json'}
        if result.get('input_configuration') is not None:
            # Optional existing configuration project, alongside unchanged NPZ
            # results. Its own manifest/portable-source rules remain in force.
            if (root/'run_inputs').exists():
                old=json.loads((root/'project.json').read_text(encoding='utf-8'))
                if old.get('run_inputs')!='run_inputs':raise ValueError('Run input attachment conflicts with an existing user folder; use Save As')
            save_configuration(result['input_configuration'],temp/'run_inputs',cancelled=cancelled,progress=progress)
            managed.add('run_inputs')
        multisite_sources=attach_sources(result,temp,managed) if multisite else None
        # Optional portable copy of a verified source-backed atomic input. Old
        # projects remain unchanged/readable; missing sources are never invented.
        atomic_attachment=None;cfg=result['config']
        if cfg.model=='atomic' and getattr(cfg,'provider_schema',None)==1:
            source_path=Path(result.get('source_overrides',{}).get('mdff',cfg.source))
            # Only editor-managed documents opt into portable persistence.
            # Existing external JSON projects retain their original-source rules.
            # A completed declared result already embeds its original input
            # bytes. A matching checksum permits preserving that exact evidence,
            # never reconstructing parameters from current editor controls.
            raw=portable_mdff_bytes(cfg,source_path,meta.get('imported_mdff',{}).get('atomic_parameter_source_utf8'))
            if raw is not None:
                # Keep the portable filename short for Windows project paths.
                # The full identity is pinned in the existing file manifest.
                filename='atomic_input.json'
                if (root/filename).exists():
                    previous=json.loads((root/'project.json').read_text(encoding='utf-8'))
                    if previous.get('atomic_parameter_source',{}).get('path')!=filename:
                        raise ValueError('Project attachment name conflicts with an existing user file; use Save As')
                (temp/filename).write_bytes(raw);managed.add(filename)
                atomic_attachment=dict(path=filename,sha256=cfg.source_sha256)
        manual_attachment=None
        if cfg.model=='imported':
            source_path=Path(result.get('source_overrides',{}).get('mdff',cfg.source))
            raw=portable_mdff_bytes(cfg,source_path)
            if raw is not None:
                filename='manual_tensor.json'
                if (root/filename).exists():
                    previous=json.loads((root/'project.json').read_text(encoding='utf-8'))
                    if previous.get('manual_tensor_source',{}).get('path')!=filename:
                        raise ValueError('Project attachment name conflicts with an existing user file; use Save As')
                (temp/filename).write_bytes(raw);managed.add(filename)
                manual_attachment=dict(path=filename,sha256=cfg.source_sha256)
        if root.exists():
            for child in root.iterdir():
                if child.name in managed:continue
                check('Preserving project attachment '+child.name)
                if (child.is_symlink() or not child.resolve().is_relative_to(root)
                    or (child.is_dir() and any(p.is_symlink() or not p.resolve().is_relative_to(root) for p in child.rglob('*')))):
                    raise ValueError('Project attachments contain links; use Save As to a new directory')
                if child.is_dir():shutil.copytree(child,temp/child.name)
                else:shutil.copy2(child,temp/child.name)
        files={p.name:sha256(p) for p in temp.iterdir() if p.is_file() and p.name in managed}
        stamp=datetime.now(timezone.utc).isoformat();created=stamp
        if root.exists():
            try:created=json.loads((root/'project.json').read_text(encoding='utf-8')).get('created_utc',stamp)
            except (OSError,ValueError):pass
        manifest=dict(schema_version=SCHEMA,complete=True,reproducible_structure=bool(snapshot),created_utc=created,saved_utc=stamp,software_commit=meta.get('software_commit'),
            model=result['config'].model,channeling_model=result['config'].channeling_model,methods=list(methods),files=files,arrays=shapes,
            units=dict(reciprocal='Å⁻¹; crystallographic g=1/d, angular momentum transfer Q=2πg; numerical values unchanged',energy='eV',depth='nm',intensity=meta.get('intensity_convention','Intensity in a.u.; model-specific normalization')),
            source_provenance=dict(xmcd_path=result['config'].source if result['config'].model=='xmcd' else None,xmcd_sha256=(meta.get('source_audit',{}).get('sha256') if meta.get('source_audit') else result['config'].source_sha256) if result['config'].model=='xmcd' else None,
                crystal_path=snapshot.get('source') if snapshot else None,crystal_sha256=snapshot.get('sha256') if snapshot else None),
            limitations=result.get('project_warnings',[]),array_convention='method__edge__field maps(qy,qx); method__field spectra(energy); method__amplitudes(depth,beam); explicit labels; no pickle')
        if atomic_attachment:manifest['atomic_parameter_source']=atomic_attachment
        if manual_attachment:manifest['manual_tensor_source']=manual_attachment
        if multisite_sources is not None:manifest['multisite_sources']=multisite_sources
        if result.get('input_configuration') is not None:manifest['run_inputs']='run_inputs'
        _json(temp/'project.json',manifest);check('Validating saved project');load_project(temp,progress=lambda s:None)
        check('Finalizing complete project')
        if root.exists() or root.is_symlink():
            if not replace_existing:
                raise FileExistsError('Output folder appeared during Save As; choose a new folder: '+str(root))
            _rename_folder(root,backup,cancelled)
        try:_rename_folder(temp,root,cancelled)
        except BaseException:
            if backup.exists():_rename_folder(backup,root)
            raise
        if backup.exists() and backup.resolve().parent==root.parent and backup.name.startswith('.rb_'):shutil.rmtree(backup)
        return root
    finally:
        if temp.exists() and temp.resolve().parent==root.parent and temp.name.startswith('.r_'):shutil.rmtree(temp)


def declared_source_path(path, base):
    """Resolve external declarations from the project, not the process CWD."""
    path = Path(path)
    return (Path(base)/path).resolve() if base is not None and not path.is_absolute() else path


def source_status(result):
    cfg=result['config'];status={}
    overrides=result.get('source_overrides',{})
    def entry(key,expected,original):
        # A live Locate operation already chose a path in the caller's context.
        # Only the saved external declaration is relative to the project.
        path=Path(overrides[key]).resolve() if key in overrides else declared_source_path(original,result.get('project_path'))
        try:available=path.is_file();verified=bool(expected and available and sha256(path)==expected)
        except OSError:available=False;verified=False
        return dict(path=str(path),original_path=original,sha256=expected,available=available,verified=verified)
    if cfg.model=='xmcd':
        expected=cfg.source_sha256 or (result['metadata'].get('source_audit') or {}).get('sha256','')
        status['xmcd']=entry('xmcd',expected,cfg.source)
    if cfg.model=='imported' or (cfg.model=='atomic' and getattr(cfg,'provider_schema',None)==1):
        status['mdff']=entry('mdff',cfg.source_sha256,cfg.source)
    if cfg.model=='multisite':
        for gid,group in result.get('groups',{}).items():
            source=group['metadata']['source'];original=source['path']
            key='group:'+gid
            status[key]=entry(key,source.get('sha256',''),original)
    s=result.get('structure_snapshot')
    if s and s.get('sha256'):
        status['cif']=entry('cif',s['sha256'],s['source'])
    return status


def frame_rerun_reason(result):
    """Preserve saved viewing, but never reinterpret a changed structural frame."""
    frame=result.get('metadata',{}).get('frame')
    snapshot=result.get('structure_snapshot')
    if frame is None or snapshot is None:
        return 'Saved frame or crystal snapshot is missing; saved results remain viewable, but orientation-dependent inputs must be re-entered before rerunning.'
    try:frame=np.asarray(frame,dtype=float)
    except (TypeError,ValueError):return 'Saved frame is invalid; re-enter orientation-dependent inputs before rerunning.'
    if frame.shape!=(3,3) or not np.isfinite(frame).all():
        return 'Saved frame is invalid; re-enter orientation-dependent inputs before rerunning.'
    from emcd_sim.crystal_geometry.structure import orientation
    try:expected=orientation(structure_data.restore_structure(snapshot).atoms.cell.array,result['settings'].zone,result['settings'].target)
    except (ValueError,TypeError,np.linalg.LinAlgError):
        return 'Saved structural orientation/target is incompatible; saved results remain viewable, but re-enter geometry before rerunning.'
    if not np.allclose(frame,expected,atol=1e-12,rtol=0):
        return ('Saved project uses an earlier local frame. Saved plots remain viewable; '
                're-enter tilt and detector coordinates in the current target-aligned frame before rerunning.')
    return ''


def elastic_provider_reason(result):
    recorded=result.get('metadata',{}).get('elastic_provider')
    if recorded:
        try:
            from emcd_sim.elastic_propagation.factor_providers import provider_provenance
            species=result['structure_snapshot']['species']
            actual=provider_provenance(species,result['settings'].elastic_provider)
            for key in ('provider','coefficient_data_sha256','source_sha256','upstream_commit'):
                if key in recorded and actual.get(key)!=recorded[key]:
                    return 'Elastic provider provenance mismatch; saved results remain viewable, but rerun is blocked.'
        except (ValueError,OSError,KeyError,ImportError) as exc:
            return 'Saved elastic provider unavailable: '+str(exc)
    return ''


def rerun_reason(result):
    meta=result.get('metadata',{})
    retired=retired_processing_reason(meta.get('mdff',{}),meta)
    if retired:return retired
    provider_reason=elastic_provider_reason(result)
    if provider_reason:return provider_reason
    if result.get('fft_recipe_error'):return result['fft_recipe_error']
    if not result.get('structure_snapshot'):return 'Original numeric crystal snapshot is missing; legacy results are read-only.'
    reason=frame_rerun_reason(result)
    if reason:return reason
    for name,s in source_status(result).items():
        if not s['verified']:return (name+' source unavailable or SHA256 mismatch at '+s['path']+
            '; locate the original source before rerunning.')
    if result['config'].model=='multisite' and not result.get('configuration'):
        return 'Complete multi-site provider configuration declarations are unavailable; saved results remain viewable.'
    return ''


def saved_fft_generators(arrays,mesh,*,row_complement=None):
    """Recover an old full FFT cell from its ordered integer table, never a preset."""
    direct=arrays.get('fft_full__generators')
    h=arrays.get('fft_full__beam_hkl')
    if direct is not None:
        b=np.asarray(direct)
    elif h is not None and h.shape==(mesh*mesh,3):
        b=np.array([h[mesh],h[1]])
    elif h is not None and h.shape==(mesh,3) and row_complement is not None:
        b=np.array([h[1],row_complement])
        f=np.rint(np.fft.fftfreq(mesh)*mesh).astype(int)
        if not np.array_equal(h,f[:,None]*b[0]):raise ValueError('Saved reduced FFT table is inconsistent; results remain viewable only.')
    else:
        raise ValueError('Saved FFT cell cannot be verified; results remain viewable, but re-enter FFT sampling before rerunning.')
    if b.shape!=(2,3) or not np.isfinite(b).all() or not np.array_equal(b,np.rint(b)) or np.linalg.matrix_rank(b)!=2:
        raise ValueError('Saved FFT generators are invalid; re-enter FFT sampling before rerunning.')
    if h is not None and h.shape==(mesh*mesh,3):
        f=np.rint(np.fft.fftfreq(mesh)*mesh).astype(int)
        m,n=np.meshgrid(f,f,indexing='ij')
        if not np.array_equal(h,(m[...,None]*b[0]+n[...,None]*b[1]).reshape(-1,3)):
            raise ValueError('Saved FFT table and cell disagree; results remain viewable only.')
    return tuple(tuple(int(v) for v in row) for row in b)


def load_project(path,*,legacy=False,cancelled=lambda:False,progress=lambda s:None):
    requested=Path(path).resolve()
    root,manifest_path=(requested.parent,requested) if requested.is_file() else (requested,requested/'project.json')
    manifest=None
    check=partial(progress_checkpoint,cancelled=cancelled,progress=progress)
    check('Validating project metadata')
    if manifest_path.exists():
        manifest=json.loads(manifest_path.read_text(encoding='utf-8'))
        if manifest.get('schema_version')!=SCHEMA or manifest.get('complete') is not True:raise ValueError('Unsupported or incomplete project manifest')
        if manifest.get('kind')=='configuration':raise ValueError('Configuration-only project: use load_configuration; calculated results are not saved')
        required=set(ARRAY_FILES)|{'metadata.json','comparison_metadata.json','input_parameters.json','structure.json','validity.json'}
        if not required<=set(manifest.get('files',{})):raise ValueError('Incomplete project required-file manifest')
        for name,digest in manifest['files'].items():
            check('Verifying '+name);p=safe_path(root,name)
            if not p.is_file() or sha256(p)!=digest:raise ValueError('Missing or corrupted project file: '+name)
    elif not legacy:raise ValueError('No project.json; use Import Existing Result for read-only Stage B/C exports')
    check('Loading numeric arrays')
    angular=_read_npz(root/'angular_maps.npz');spectra=_read_npz(root/'virtual_detector_eels.npz')
    diffraction=_read_npz(root/'diffraction_pattern.npz') if (root/'diffraction_pattern.npz').exists() else {}
    if manifest:
        for name,values in zip(ARRAY_FILES,(angular,spectra,diffraction)):
            specs=manifest['arrays'][name]
            if set(values)!=set(specs):raise ValueError('Project array names differ from manifest')
            for key,a in values.items():
                if list(a.shape)!=specs[key]['shape'] or str(a.dtype)!=specs[key]['dtype']:raise ValueError('Project array shape/dtype mismatch: '+key)
    meta=json.loads((root/'metadata.json').read_text(encoding='utf-8'))
    cm=json.loads((root/'comparison_metadata.json').read_text(encoding='utf-8')) if (root/'comparison_metadata.json').exists() else {}
    if meta.get('mdff_provider')=='multisite' and 'multisite_results' not in cm:raise ValueError('Saved multi-site result records are missing')
    if 'multisite_results' in cm and cm['multisite_results'].get('version')!=1:raise ValueError('Unsupported saved multi-site result extension')
    snapshot=json.loads((root/'structure.json').read_text(encoding='utf-8')) if manifest else meta.get('structure_snapshot')
    labels=cm.get('method_labels',meta.get('method_labels',[meta.get('method','bloch')]))
    methods={};q=angular['qx'];qy=angular['qy'];fft_recipe_error=''
    for name in labels:
        check('Reconstructing saved '+name+' plotting context');mmeta=cm.get('methods',{}).get(name,meta)
        multisite='multisite_results' in cm
        descriptor=cm.get('multisite_results',{}).get('methods',{}).get(name)
        if multisite:
            from .project_configuration import _decode_config
            cfg=_decode_config(descriptor['config'])
        else:cfg=config_from_dict(mmeta['mdff'])
        settings=settings_from_dict(mmeta['settings'],historical_ni=type(cfg) is NiForwardSettings)
        if cfg.propagation!='bloch' and cfg.fft_generators is None:
            from dataclasses import replace
            try:
                complement=None
                if cfg.systematic_row and snapshot:
                    from emcd_sim.crystal_geometry.lattice import Crystal
                    from emcd_sim.crystal_geometry.projected_cell import ProjectedGeometry
                    source=Crystal(np.asarray(snapshot['lattice_angstrom']),snapshot['fractional_positions'],tuple(snapshot['species']))
                    cell=ProjectedGeometry.from_crystal(source,settings.zone,settings.target,frame=mmeta['frame'])
                    complement=cell.generators[1]
                cfg=replace(cfg,fft_generators=saved_fft_generators(diffraction,cfg.fft_grid,row_complement=complement))
            except ValueError as exc:fft_recipe_error=str(exc)
        hkl=np.asarray(mmeta['beam_hkl']);g=np.asarray(mmeta['g']);frame=np.asarray(mmeta['frame']);za=np.asarray(mmeta['za_q'])
        if (hkl.ndim!=2 or hkl.shape[1]!=3 or g.shape!=(len(hkl),2) or len(set(map(tuple,hkl)))!=len(hkl)
            or settings.target not in set(map(tuple,hkl)) or frame.shape!=(3,3) or za.shape!=(2,)
            or not np.isfinite(g).all() or not np.isfinite(za).all() or not np.allclose(frame@frame.T,np.eye(3),atol=1e-12)):
            raise ValueError('Saved diffraction/frame/target plotting context is inconsistent')
        if not {'pair_reason','limitations'}<=set(mmeta):raise ValueError('Saved method metadata lacks required interpretation fields')
        from emcd_sim.inelastic_transitions.edge_sampling import selected_samples
        edge_labels=list(descriptor['total']['maps']) if multisite else [edge for edge,_ in selected_samples(cfg)]
        if multisite:
            from .multisite_project import restore_entry
            fields=restore_entry(descriptor['total'],angular,spectra)['maps']
        else:fields={edge:{k.split('__')[2]:v for k,v in angular.items() if k.startswith(name+'__'+edge+'__')} for edge in edge_labels}
        if not any(fields.values()):
            fields={edge:{k[len(edge)+1:]:v for k,v in angular.items() if k.startswith(edge+'_')} for edge in edge_labels}
        sp=restore_entry(descriptor['total'],angular,spectra)['spectra'] if multisite else {k.split('__',1)[1]:v for k,v in spectra.items() if k.startswith(name+'__')}
        if not sp:sp={k:v for k,v in spectra.items() if k!='method_labels' and '__' not in k}
        C=angular.get(name+'__coherence',angular.get('coherence'))
        amps=diffraction.get(name+'__amplitudes',angular.get('amplitudes'));z=diffraction.get('depth_nm',angular.get('depth_nm'))
        if C is None or amps is None or z is None:raise ValueError('Saved result lacks coherence/depth/complex amplitudes')
        if q.shape!=qy.shape or q.ndim!=2 or amps.shape!=(len(z),len(mmeta['beam_hkl'])) or C.shape!=(amps.shape[1],amps.shape[1]):raise ValueError('Saved diffraction/map dimensions are inconsistent')
        if mmeta.get('angular_maps_calculated',True) is False:
            if any(fields.values()):raise ValueError('Spectra-only metadata conflicts with saved maps')
            fields={}
        for edge,m in fields.items():
            if not {'I_plus','I_minus','I_mag','I_nonmag'}<=set(m) or any(v.shape!=q.shape for v in m.values()):raise ValueError('Missing or inconsistent selected-edge maps')
            if any(not np.isfinite(m[key]).all() for key in ('I_plus','I_minus','I_mag','I_nonmag')):raise ValueError('Saved intrinsic maps must be finite')
            if any(key.startswith('D_') and not np.isfinite(v).any() for key,v in m.items()):raise ValueError('Saved available paired map has no finite support')
        if not {'energy_ev','I_A_plus','I_B_plus','I_A_minus','I_B_minus','D_raw','D_mag','D_nonmag','Sigma_ref'}<=set(sp):raise ValueError('Saved EELS is incomplete')
        e=sp['energy_ev']
        for value in (q,qy,C,amps,z,e):
            if not np.issubdtype(value.dtype,np.number) or not np.isfinite(value).all():raise ValueError('Saved coordinates/coherence/amplitudes/energy must be finite numeric arrays')
        if e.ndim!=1 or not len(e) or np.any(np.diff(e)<=0) or np.any(e<=0):raise ValueError('Saved energy axis must be positive and strictly increasing')
        for key in ('I_A_plus','I_B_plus','I_A_minus','I_B_minus','D_raw','D_mag','D_nonmag','Sigma_ref'):
            if sp[key].shape!=e.shape or not np.isfinite(sp[key]).all():raise ValueError('Saved detector spectrum dimensions/values are inconsistent')
        if not np.allclose(C,C.conj().T,rtol=1e-10,atol=1e-12):raise ValueError('Saved coherence is not Hermitian')
        model=plotting_model(mmeta,snapshot,cfg)
        weights={k:angular['weight_'+k] for k in ('A','B')}
        if any(w.shape!=q.shape or not np.isfinite(w).all() or np.any(w<0) or np.any(w>1) or not w.any() for w in weights.values()):raise ValueError('Saved fractional detector weights are inconsistent')
        methods[name]=dict(method=name,metadata=mmeta,model=model,settings=settings,config=cfg,maps=fields,spectra=sp,qx=q,qy=qy,weights=weights,coherence=C,depth_nm=z,amplitudes=amps,structure_snapshot=snapshot)
        if multisite:
            from .multisite_project import restore_groups
            restore_groups(methods[name],descriptor,angular,spectra)
    primary=cm.get('primary_method','bloch' if 'bloch' in methods else labels[0]);result=dict(methods[primary],methods=methods,comparison=cm.get('diagnostics',meta.get('comparison',{})))
    result['metadata']=meta;result['fft']={k[len('fft_full__'):]:v for k,v in diffraction.items() if k.startswith('fft_full__')}
    if result['fft']:result['fft']['summary']=result['comparison'].get('fft',{})
    warnings=list(manifest.get('limitations',[])) if manifest else ['Legacy read-only import: no integrity manifest; only available metadata retained.']
    from emcd_sim.provenance import result_convention_status
    convention_status=result_convention_status(meta)
    if convention_status['warning'] and convention_status['warning'] not in warnings:warnings.append(convention_status['warning'])
    if not snapshot:warnings.append('Missing numeric crystal snapshot: full reproducibility and Use These Settings/rerun are unavailable.')
    result.update(project_path=str(root),project_manifest=manifest,project_warnings=warnings,structure_snapshot=snapshot,read_only_legacy=manifest is None,fft_recipe_error=fft_recipe_error)
    result['project_convention_status']=convention_status
    if 'multisite_results' in cm:
        from .multisite_project import restore_context
        restore_context(result,cm['multisite_results'],manifest,root)
    if manifest and 'display_state.json' in manifest['files']:result['display_state']=json.loads((root/'display_state.json').read_text(encoding='utf-8'))
    if manifest and manifest.get('atomic_parameter_source'):
        attachment=manifest['atomic_parameter_source'];source=safe_path(root,attachment['path'])
        cfg=result['config']
        if (cfg.model!='atomic' or getattr(cfg,'provider_schema',None)!=1
                or attachment['sha256']!=cfg.source_sha256
                or manifest['files'].get(attachment['path'])!=cfg.source_sha256
                or sha256(source)!=cfg.source_sha256):
            raise ValueError('Atomic project source identity mismatch')
        result['source_overrides']=dict(mdff=str(source))
    if manifest and manifest.get('manual_tensor_source'):
        attachment=manifest['manual_tensor_source'];source=safe_path(root,attachment['path']);cfg=result['config']
        if (cfg.model!='imported' or attachment['sha256']!=cfg.source_sha256
                or manifest['files'].get(attachment['path'])!=cfg.source_sha256 or sha256(source)!=cfg.source_sha256):
            raise ValueError('Manual tensor project source identity mismatch')
        from emcd_sim.inelastic_transitions.imported_tensor import ImportedMDFF
        ImportedMDFF.load(source,cfg.source_sha256)
        result['source_overrides']=dict(mdff=str(source))
    if manifest and manifest.get('run_inputs'):
        if manifest['run_inputs']!='run_inputs':raise ValueError('Invalid saved run input location')
        result['input_configuration']=load_configuration(safe_path(root,'run_inputs'),cancelled=cancelled,progress=progress)
    check('Saved results ready; no physical recalculation')
    return result


def fingerprints(result):
    return {method+'__'+key: hashlib.sha256(np.ascontiguousarray(value).tobytes()).hexdigest()
            for method,m in result['methods'].items()
            for key,value in dict(m['spectra'], coherence=m['coherence'], amplitudes=m['amplitudes'],
                **{e+'__'+k:v for e,fields in m['maps'].items() for k,v in fields.items()}).items()}
