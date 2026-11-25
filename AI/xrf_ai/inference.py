"""Ensemble inference and conservative calibration on held-out composition groups."""
import json
import math
from pathlib import Path

import numpy as np
import torch

from .data import file_sha256, write_json
from .preprocess import rebin_counts, spectral_features
from .schema import input_metadata
from .training import choose_device, load_checkpoint, predict_dataset


def calibrate(checkpoints, data, output, alpha=0.1, device='auto'):
    if not 0 < alpha < 1:
        raise ValueError('alpha must lie strictly between zero and one')
    pred, _, target, groups, schema, hashes = predict_dataset(
        checkpoints, data, 'calibration', device)
    residual = np.abs(pred.mean(axis=0) - target)
    group_scores = np.stack([residual[groups == group].max(axis=0)
                             for group in sorted(set(groups.tolist()))])
    n = len(group_scores)
    rank = math.ceil((n + 1) * (1 - alpha))
    quantile = (np.ones(target.shape[1]) if rank > n else
                np.sort(group_scores, axis=0)[rank - 1])
    result = {
        'format_version': 1, 'method': 'Per-element absolute residual; maximum over each composition group',
        'alpha': alpha, 'elements': schema['elements'], 'data_kind': schema['kind'],
        'checkpoint_sha256': hashes, 'dataset_sha256': file_sha256(data),
        'composition_groups': n, 'examples': len(target),
        'quantiles_mass_fraction': quantile.tolist(),
        'vacuous_intervals': rank > n,
        'experimental_validation': False,
        'limitations': [
            'Marginal per-element intervals, not simultaneous joint composition coverage.',
            'Coverage relies on exchangeability of calibration and future composition groups.',
            'Synthetic calibration does not establish real-measurement coverage.',
        ],
    }
    write_json(output, result)
    return result


def predict_spectrum(checkpoints, counts, source_edges, metadata=None,
                     calibration=None, device='auto', allow_clean=False):
    if not checkpoints:
        raise ValueError('At least one checkpoint is required')
    device = choose_device(device)
    numeric, categorical = input_metadata(metadata or {})
    predictions, probabilities, hashes, flags = [], [], [], set()
    first = None
    retained_values = []
    for path in checkpoints:
        model, encoder, checkpoint = load_checkpoint(path, device)
        if checkpoint['data_kind'] == 'clean_yield' and not allow_clean:
            raise ValueError('A clean-yield checkpoint cannot quantify a measured spectrum. Train on detector-count data first.')
        if first is None:
            first = checkpoint
        elif (checkpoint['elements'] != first['elements'] or
              checkpoint['energy_edges'] != first['energy_edges'] or
              checkpoint['data_kind'] != first['data_kind']):
            raise ValueError('Ensemble checkpoints have incompatible spectra or element vocabularies')
        aligned, coverage, retained = rebin_counts(counts, source_edges, checkpoint['energy_edges'])
        retained_values.append(retained)
        features = spectral_features(aligned[None, :], coverage[None, :])
        numbers, categories = encoder.transform(numeric[None, :], np.asarray([categorical]), aligned[None, :])
        flags.update(encoder.input_flags(numeric, categorical))
        if retained < 0.99:
            flags.add('counts_outside_model_energy_range')
        if np.mean(coverage) < 0.99:
            flags.add('partial_energy_coverage')
        with torch.no_grad():
            output = model(torch.from_numpy(features).to(device),
                           torch.from_numpy(numbers).to(device),
                           torch.from_numpy(categories).to(device))
        predicted = output['fractions'][0].float().cpu().numpy()
        probability = output['presence_logits'][0].sigmoid().float().cpu().numpy()
        if not np.all(np.isfinite(predicted)) or not np.all(np.isfinite(probability)):
            raise RuntimeError('Model produced a non-finite prediction')
        predictions.append(predicted)
        probabilities.append(probability)
        hashes.append(file_sha256(path))
        del model
    if len(set(hashes)) != len(hashes):
        raise ValueError('Duplicate checkpoints do not form an independent ensemble')
    mean = np.mean(predictions, axis=0)
    spread = np.std(predictions, axis=0, ddof=1) if len(predictions) > 1 else None
    interval = None
    calibration_data = None
    if calibration:
        calibration_data = json.loads(Path(calibration).read_text())
        if (calibration_data.get('format_version') != 1 or
                calibration_data['elements'] != first['elements'] or
                calibration_data['data_kind'] != first['data_kind'] or
                calibration_data['checkpoint_sha256'] != hashes):
            raise ValueError('Calibration belongs to a different checkpoint ensemble')
        q = np.asarray(calibration_data['quantiles_mass_fraction'])
        if q.shape != mean.shape or not np.all(np.isfinite(q)) or np.any(q < 0):
            raise ValueError('Invalid calibration quantiles')
        interval = np.stack((np.maximum(0, mean - q), np.minimum(1, mean + q)), axis=1)
        if calibration_data['data_kind'] != 'measured_counts':
            flags.add('intervals_calibrated_on_synthetic_data_only')
        if calibration_data['vacuous_intervals']:
            flags.add('too_few_calibration_groups_for_informative_intervals')
    else:
        flags.add('prediction_intervals_not_calibrated')
    if first['data_kind'] in ('demo_counts', 'clean_yield'):
        flags.add('research_only_checkpoint')
    flags.add('independent_real_specimen_validation_required')
    elements = []
    for index, element in enumerate(first['elements']):
        elements.append({
            'element': element, 'mass_fraction': float(mean[index]),
            'wt_percent': float(mean[index] * 100),
            'presence_probability_uncalibrated': float(np.mean(probabilities, axis=0)[index]),
            'ensemble_std_wt_percent': float(spread[index] * 100) if spread is not None else None,
            'interval_wt_percent': (interval[index] * 100).tolist() if interval is not None else None,
        })
    return {
        'status': 'research_prediction', 'elements': elements,
        'mass_fraction_sum': float(mean.sum()), 'ensemble_members': len(hashes),
        'checkpoint_sha256': hashes, 'training_data_kind': first['data_kind'],
        'retained_count_fraction': min(retained_values), 'flags': sorted(flags),
        'experimental_validation': False,
        'interval_alpha': calibration_data['alpha'] if calibration_data else None,
        'note': 'Mass balance is over the checkpoint element vocabulary; unmodeled elements cannot be excluded.',
    }
