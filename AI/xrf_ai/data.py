"""Portable NumPy datasets; HDF5 is used only by the management-side importers."""
from contextlib import ExitStack
import csv
import hashlib
import json
import os
from pathlib import Path
import tempfile

import numpy as np

from .preprocess import edges_from_centers, read_spectrum_csv, rebin_counts
from .schema import (CATEGORICAL_FIELDS, ELEMENTS, KINDS, NUMERIC_FIELDS, SPLITS,
                     composition, composition_key, grouped_splits, input_metadata)


def file_sha256(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.tmp')
    temporary.write_text(json.dumps(value, indent=2, allow_nan=False) + '\n')
    os.replace(temporary, path)


def save_records(records, output, edges, kind, elements=ELEMENTS, seed=42, notes=None):
    output = Path(output)
    if output.exists():
        raise FileExistsError(output)
    if kind not in KINDS or not records:
        raise ValueError('Need a supported data kind and at least one record')
    if len(elements) != len(set(elements)) or any(e not in ELEMENTS for e in elements):
        raise ValueError('Element vocabulary must contain unique supported symbols')
    compositions = [composition(r['composition']) for r in records]
    omitted = set().union(*(set(c) for c in compositions)) - set(elements)
    if omitted:
        raise ValueError(f'Element vocabulary would discard sample mass: {sorted(omitted)}')
    groups = [composition_key(c) for c in compositions]
    parents = {}
    identifiers = [str(r['id']) for r in records]
    if len(set(identifiers)) != len(identifiers):
        raise ValueError('Duplicate record identifiers')
    for record, group in zip(records, groups):
        parent = str(record['parent_id'])
        if parent in parents and parents[parent] != group:
            raise ValueError('One parent specimen/configuration has conflicting compositions')
        parents[parent] = group
    targets = np.asarray([[c.get(e, 0) for e in elements] for c in compositions],
                         dtype=np.float32)
    metadata = [input_metadata(r.get('metadata', {})) for r in records]
    arrays = {
        'counts': np.stack([r['counts'] for r in records]).astype(np.float32),
        'coverage': np.stack([r['coverage'] for r in records]).astype(np.float32),
        'targets': targets,
        'numeric': np.stack([m[0] for m in metadata]),
        'categorical': np.asarray([m[1] for m in metadata]),
        'ids': np.asarray(identifiers),
        'parent_ids': np.asarray([str(r['parent_id']) for r in records]),
        'group_keys': np.asarray(groups),
        'splits': grouped_splits(groups, seed),
        'energy_edges': np.asarray(edges, dtype=np.float64),
        'record_metadata': np.asarray([json.dumps(r.get('audit', {}), sort_keys=True)
                                       for r in records]),
    }
    schema = {
        'version': 1, 'kind': kind, 'elements': list(elements),
        'numeric_fields': list(NUMERIC_FIELDS),
        'categorical_fields': list(CATEGORICAL_FIELDS),
        'split_policy': 'Exact canonical compositions grouped before augmentation',
        'split_seed': seed, 'notes': notes or [],
        'experimental_validation': False,
    }
    arrays['schema_json'] = np.asarray(json.dumps(schema, sort_keys=True))
    validate_arrays(arrays)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=output.parent, suffix='.npz', delete=False) as f:
        temporary = Path(f.name)
    try:
        np.savez_compressed(temporary, **arrays)
        os.link(temporary, output)  # Refuse replacement even if another writer raced us.
    finally:
        temporary.unlink(missing_ok=True)
    summary = dataset_summary(arrays)
    summary['sha256'] = file_sha256(output)
    write_json(output.with_suffix('.summary.json'), summary)
    return summary


def validate_arrays(arrays):
    schema = json.loads(str(arrays['schema_json']))
    if schema['version'] != 1 or schema['kind'] not in KINDS:
        raise ValueError('Unsupported dataset version or kind')
    if (not schema['elements'] or len(set(schema['elements'])) != len(schema['elements']) or
            any(e not in ELEMENTS for e in schema['elements'])):
        raise ValueError('Invalid element vocabulary')
    if (schema['numeric_fields'] != list(NUMERIC_FIELDS) or
            schema['categorical_fields'] != list(CATEGORICAL_FIELDS)):
        raise ValueError('Dataset metadata schema does not match this implementation')
    counts, coverage, targets = (arrays[k] for k in ('counts', 'coverage', 'targets'))
    if counts.ndim != 2 or coverage.shape != counts.shape:
        raise ValueError('Counts and coverage must have matching [examples, channels] shapes')
    n, channels = counts.shape
    if (n < 1 or targets.shape != (n, len(schema['elements'])) or
            arrays['numeric'].shape != (n, len(NUMERIC_FIELDS)) or
            arrays['categorical'].shape != (n, len(CATEGORICAL_FIELDS)) or
            arrays['energy_edges'].shape != (channels + 1,)):
        raise ValueError('Invalid dataset array dimensions')
    for name in ('ids', 'parent_ids', 'group_keys', 'splits', 'record_metadata'):
        if arrays[name].shape != (n,):
            raise ValueError(f'Invalid {name} dimensions')
    if len(set(arrays['ids'].tolist())) != n:
        raise ValueError('Duplicate dataset IDs')
    if (not np.all(np.isfinite(counts)) or np.any(counts < 0) or
            np.any(counts.sum(axis=1) <= 0) or not np.all(np.isfinite(coverage)) or
            np.any(coverage < 0) or np.any(coverage > 1) or
            np.any(counts[coverage == 0] != 0)):
        raise ValueError('Invalid spectra or energy coverage')
    if (not np.all(np.isfinite(targets)) or np.any(targets < 0) or
            not np.allclose(targets.sum(axis=1), 1, atol=1e-5) or
            np.any(np.isinf(arrays['numeric'])) or
            not np.all(np.isfinite(arrays['energy_edges'])) or
            np.any(np.diff(arrays['energy_edges']) <= 0)):
        raise ValueError('Invalid mass fractions, metadata or energy grid')
    if set(arrays['splits'].tolist()) != set(SPLITS):
        raise ValueError('Dataset must contain all four reserved splits')
    for grouping in ('parent_ids', 'group_keys'):
        ownership = {}
        for group, split in zip(arrays[grouping], arrays['splits']):
            if group in ownership and ownership[group] != split:
                raise ValueError(f'Data leakage: {grouping} crosses dataset splits')
            ownership[group] = split
    return schema


def load_dataset(path):
    with np.load(path, allow_pickle=False) as archive:
        arrays = {key: archive[key] for key in archive.files}
    schema = validate_arrays(arrays)
    return arrays, schema


def dataset_summary(arrays):
    schema = validate_arrays(arrays)
    return {
        'schema': schema, 'examples': len(arrays['counts']),
        'composition_groups': len(set(arrays['group_keys'].tolist())),
        'parent_configurations': len(set(arrays['parent_ids'].tolist())),
        'channels': arrays['counts'].shape[1],
        'energy_range_kev': [float(arrays['energy_edges'][0]), float(arrays['energy_edges'][-1])],
        'splits': {s: int(np.count_nonzero(arrays['splits'] == s)) for s in SPLITS},
        'element_positive_examples': dict(zip(schema['elements'],
                                               (arrays['targets'] > 0).sum(axis=0).tolist())),
    }


def _json_dataset(group, key):
    value = group[key][()]
    if isinstance(value, bytes):
        value = value.decode()
    return json.loads(value)


def _case_metadata(group):
    parameters = _json_dataset(group, 'parameter_json')
    config = _json_dataset(group, 'geant4_parameters_json') if 'geant4_parameters_json' in group else {}
    values = dict(parameters)
    tube, detector = config.get('xray_tube', {}), config.get('detector', {})
    values['anode_material'] = tube.get('anode_symbol', '')
    values['detector_material'] = detector.get('material', {}).get('material_name', '')
    # current/live time are acquisition settings, not transport defaults.
    return parameters, values


def prepare_clean(input_dir, output, edges, limit=None, seed=42):
    import h5py
    paths = sorted(Path(input_dir).glob('shard_*.h5'))
    if not paths:
        paths = sorted(Path(input_dir).glob('row_*.h5'))
    if not paths:
        raise ValueError('No shard_*.h5 or row_*.h5 files found')
    records = []
    for path in paths:
        before = (path.stat().st_size, path.stat().st_mtime_ns)
        with h5py.File(path, 'r') as handle:
            groups = handle['simulations']
            names = sorted(groups, key=lambda k: int(k.rsplit('_', 1)[-1]))
            for name in names:
                group = groups[name]
                if not bool(group.attrs.get('completed', False)):
                    raise ValueError(f'Incomplete source case: {path}:{name}')
                parameters, metadata = _case_metadata(group)
                primaries = int(group.attrs.get('beam_on', 0))
                if primaries < 2:
                    raise ValueError(f'Missing valid primary count: {path}:{name}')
                events = group['events']
                size = len(events['Energy'])
                if any(len(events[k]) != size for k in ('Weight', 'EventId')):
                    raise ValueError(f'Event column length mismatch: {name}')
                histogram = np.zeros(len(edges) - 1, dtype=np.float64)
                for start in range(0, size, 500_000):
                    energy, weight, ids = (np.asarray(events[k][start:start + 500_000])
                                            for k in ('Energy', 'Weight', 'EventId'))
                    if (not np.all(np.isfinite(energy)) or np.any(energy < 0) or
                            not np.all(np.isfinite(weight)) or np.any(weight < 0) or
                            not np.issubdtype(ids.dtype, np.integer) or
                            np.any(ids < 0) or np.any(ids >= primaries)):
                        raise ValueError(f'Invalid weighted events: {name}')
                    valid = (energy >= edges[0]) & (energy < edges[-1])
                    histogram += np.histogram(energy[valid], bins=edges,
                                               weights=weight[valid])[0]
                if histogram.sum() <= 0:
                    raise ValueError(f'No signal in energy range: {name}')
                raw = json.dumps(parameters, sort_keys=True)
                key = hashlib.sha256(raw.encode()).hexdigest()
                mean, se = float(group.attrs.get('spectrum_yield', 0)), float(group.attrs.get('spectrum_se', np.nan))
                relative = se / mean if mean > 0 and np.isfinite(se) else None
                records.append({
                    'id': f'{path.name}:{name}', 'parent_id': key,
                    'composition': parameters['sample_composition'], 'metadata': metadata,
                    'counts': histogram / primaries, 'coverage': np.ones(len(histogram)),
                    'audit': {'source': str(path.resolve()), 'group': name,
                              'source_size_bytes': before[0], 'source_mtime_ns': before[1],
                              'configuration_sha256': key, 'actual_primaries': primaries,
                              'total_yield_relative_mc_se': relative,
                              'physics_equivalence': 'not_verified',
                              'note': 'Weighted yield per primary; no detector acquisition noise'},
                })
                if len(records) % 16 == 0:
                    print(f'Prepared {len(records)} clean cases', flush=True)
                if limit and len(records) >= limit:
                    break
        if before != (path.stat().st_size, path.stat().st_mtime_ns):
            raise ValueError(f'Source changed during reading: {path}')
        if limit and len(records) >= limit:
            break
    return save_records(records, output, edges, 'clean_yield', seed=seed, notes=[
        'Research input: not a measured-count training set.',
        'Monte Carlo error is retained separately; descendants are not treated as Poisson counts.',
        'The existing local campaign fixes sample density at 5 g/cm^3.',
        'Source file hashes were not computed; per-case input hashes and source stats are retained.',
    ])


def prepare_noisy(manifest, output, edges, limit=None, seed=42):
    import h5py
    manifest = Path(manifest).resolve()
    with manifest.open(newline='') as handle:
        jobs = list(csv.DictReader(handle))
    records = []
    with ExitStack() as stack:
        handles = {}

        def source(value):
            path = Path(value)
            path = path if path.is_absolute() else manifest.parent / path
            path = path.resolve()
            if path not in handles:
                handles[path] = stack.enter_context(h5py.File(path, 'r'))
            return handles[path]

        for job in jobs[:limit] if limit else jobs:
            clean = source(job['clean_h5'])[job['clean_group']]
            noisy_file = source(job['noisy_h5'])
            noisy = noisy_file[job['noisy_group']]
            if not bool(clean.attrs.get('completed', False)) or not bool(noisy.attrs.get('completed', False)):
                raise ValueError('Clean and noisy cases must both be completed')
            if not bool(noisy_file.attrs.get('processing_completed', False)):
                raise ValueError('Noise output has not been finalized')
            parameters, metadata = _case_metadata(clean)
            for key in NUMERIC_FIELDS:
                if key in noisy.attrs:
                    metadata[key] = float(noisy.attrs[key])
            counts, coverage, retained = rebin_counts(
                noisy['spectrum_counts'][()], edges_from_centers(noisy['energy_kev'][()]), edges)
            parent = hashlib.sha256(json.dumps(parameters, sort_keys=True).encode()).hexdigest()
            records.append({
                'id': str(job['noisy_h5']) + ':' + job['noisy_group'], 'parent_id': parent,
                'composition': parameters['sample_composition'], 'metadata': metadata,
                'counts': counts, 'coverage': coverage,
                'audit': {'clean_h5': job['clean_h5'], 'clean_group': job['clean_group'],
                          'noisy_h5': job['noisy_h5'], 'noisy_group': job['noisy_group'],
                          'retained_count_fraction': retained,
                          'noise_seed': int(noisy.attrs.get('noise_seed', -1)),
                          'physics_equivalence': 'not_verified'},
            })
    return save_records(records, output, edges, 'simulated_counts', seed=seed,
                        notes=['Detector-noise bridge output; real-specimen validation is still required.'])


def prepare_manifest(manifest, output, edges, kind='measured_counts', seed=42):
    manifest = Path(manifest).resolve()
    with manifest.open(newline='') as handle:
        rows = list(csv.DictReader(handle))
    records = []
    for row in rows:
        if not row.get('specimen_id'):
            raise ValueError('Every reference measurement requires specimen_id')
        path = Path(row['spectrum_csv'])
        path = path if path.is_absolute() else manifest.parent / path
        raw_counts, raw_edges = read_spectrum_csv(path)
        counts, coverage, retained = rebin_counts(raw_counts, raw_edges, edges)
        records.append({
            'id': str(path.resolve()), 'parent_id': row['specimen_id'],
            'composition': row['composition_json'],
            'metadata': json.loads(row.get('metadata_json') or '{}'),
            'counts': counts, 'coverage': coverage,
            'audit': {'source': str(path.resolve()), 'source_sha256': file_sha256(path),
                      'retained_count_fraction': retained},
        })
    return save_records(records, output, edges, kind, seed=seed)


def make_demo(output, groups=256, variants=2, seed=42, bins=512, max_energy=20):
    rng = np.random.default_rng(seed)
    edges = np.linspace(0, max_energy, bins + 1)
    energy = (edges[:-1] + edges[1:]) / 2
    templates = []
    for a, b in ((6.40, 7.06), (8.04, 8.90), (8.64, 9.57)):
        curve = np.exp(-0.5 * ((energy - a) / 0.07)**2)
        curve += 0.15 * np.exp(-0.5 * ((energy - b) / 0.08)**2)
        templates.append(curve / curve.sum())
    templates = np.asarray(templates)
    records = []
    for index in range(groups):
        fractions = rng.dirichlet(np.ones(3))
        fractions[rng.random(3) < 0.25] = 0
        if not fractions.any():
            fractions[index % 3] = 1
        fractions /= fractions.sum()
        comp = dict(zip(('Fe', 'Cu', 'Zn'), fractions.tolist()))
        for variant in range(variants):
            exposure = float(rng.uniform(5, 60))
            expectation = (fractions @ templates) * exposure * 1000
            counts = rng.poisson(expectation).astype(np.float32)
            records.append({
                'id': f'demo-{index}-{variant}', 'parent_id': f'demo-{index}',
                'composition': comp, 'counts': counts, 'coverage': np.ones(bins),
                'metadata': {'tube_kV': 50, 'current_ma': 1, 'live_time_s': exposure,
                             'fwhm_ev': 165, 'anode_material': 'W', 'detector_material': 'Si'},
                'audit': {'purpose': 'Toy Gaussian peak mixtures; not Geant4 or XRF validation'},
            })
    return save_records(records, output, edges, 'demo_counts', elements=('Fe', 'Cu', 'Zn'),
                        seed=seed, notes=['Synthetic software test only.'])
