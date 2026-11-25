"""Training, held-out evaluation, and versioned weights-only checkpoints."""
import copy
from datetime import datetime, timezone
import json
from pathlib import Path
import random
import time

import numpy as np
import torch
from torch import nn
from torch.utils.data import DataLoader, Dataset

from .data import file_sha256, load_dataset, write_json
from .model import MetadataEncoder, SpectralTransformer
from .preprocess import spectral_features


def read_config(name):
    path = Path(name)
    if not path.exists():
        path = Path(__file__).parent / 'configs' / (str(name) + '.json')
    result = json.loads(path.read_text())
    t = result['training']
    if (t['epochs'] < 1 or t['batch_size'] < 1 or t['learning_rate'] <= 0 or
            t['patience'] < 1 or t['fraction_epsilon'] <= 0):
        raise ValueError('Invalid training configuration')
    return result


class SpectrumDataset(Dataset):
    def __init__(self, arrays, indices, metadata):
        self.arrays = arrays
        self.indices = np.asarray(indices)
        self.numeric, self.categorical = metadata.transform(
            arrays['numeric'], arrays['categorical'], arrays['counts'])

    def __len__(self):
        return len(self.indices)

    def __getitem__(self, position):
        index = self.indices[position]
        features = spectral_features(self.arrays['counts'][index:index + 1],
                                     self.arrays['coverage'][index:index + 1])[0]
        return (torch.from_numpy(features), torch.from_numpy(self.numeric[index]),
                torch.from_numpy(self.categorical[index]),
                torch.from_numpy(self.arrays['targets'][index]))


def choose_device(name):
    if name == 'auto':
        name = 'cuda' if torch.cuda.is_available() else 'cpu'
    if name == 'cuda' and not torch.cuda.is_available():
        raise RuntimeError('CUDA requested but unavailable')
    return torch.device(name)


def make_loader(arrays, indices, metadata, batch_size=16, shuffle=False, seed=42):
    generator = torch.Generator().manual_seed(seed)
    return DataLoader(SpectrumDataset(arrays, indices, metadata), batch_size=batch_size,
                      shuffle=shuffle, num_workers=0, generator=generator,
                      pin_memory=torch.cuda.is_available())


@torch.no_grad()
def predict_loader(model, loader, device):
    model.eval()
    predictions, probabilities, targets = [], [], []
    for features, numeric, categorical, target in loader:
        result = model(features.to(device), numeric.to(device), categorical.to(device))
        predictions.append(result['fractions'].float().cpu().numpy())
        probabilities.append(result['presence_logits'].sigmoid().float().cpu().numpy())
        targets.append(target.numpy())
    if not predictions:
        raise ValueError('Requested split is empty')
    return np.concatenate(predictions), np.concatenate(probabilities), np.concatenate(targets)


def metrics(predictions, probabilities, targets, elements):
    difference = predictions - targets
    present, detected = targets > 0, probabilities >= 0.5
    per_element = {}
    for i, element in enumerate(elements):
        positive, absent = present[:, i], ~present[:, i]
        tp = int(np.count_nonzero(detected[:, i] & positive))
        fp = int(np.count_nonzero(detected[:, i] & absent))
        per_element[element] = {
            'mae_wt_percent': float(np.abs(difference[:, i]).mean() * 100),
            'bias_wt_percent': float(difference[:, i].mean() * 100),
            'positive_examples': int(positive.sum()),
            'positive_mae_wt_percent': float(np.abs(difference[positive, i]).mean() * 100) if positive.any() else None,
            'presence_precision_at_0_5': tp / (tp + fp) if tp + fp else None,
            'presence_recall_at_0_5': tp / int(positive.sum()) if positive.any() else None,
            'absent_false_positive_rate_at_0_5': fp / int(absent.sum()) if absent.any() else None,
        }
    concentration_bands = {}
    for name, mask in (
        ('major_ge_10wtpct', targets >= 0.1),
        ('minor_1_to_10wtpct', (targets >= 0.01) & (targets < 0.1)),
        ('trace_below_1wtpct', (targets > 0) & (targets < 0.01)),
        ('absent', targets == 0),
    ):
        concentration_bands[name] = {'labels': int(mask.sum()),
                                    'mae_wt_percent': float(np.abs(difference[mask]).mean() * 100) if mask.any() else None}
    return {'examples': len(targets), 'mse': float(np.square(difference).mean()),
            'mae_wt_percent': float(np.abs(difference).mean() * 100),
            'rmse_wt_percent': float(np.sqrt(np.square(difference).mean()) * 100),
            'max_mass_balance_error': float(np.abs(predictions.sum(axis=1) - 1).max()),
            'per_element': per_element, 'concentration_bands': concentration_bands}


def _atomic_checkpoint(path, value):
    temporary = path.with_name(path.name + '.tmp')
    torch.save(value, temporary)
    temporary.replace(path)


def train(data, output, config='default', device='auto', members=1,
          allow_clean=False, epochs=None, seed=None):
    arrays, schema = load_dataset(data)
    if schema['kind'] == 'clean_yield' and not allow_clean:
        raise ValueError('Clean weighted yields are not measurements. Use detector-count data, or --allow-clean for a research-only run.')
    if members < 1:
        raise ValueError('members must be positive')
    settings = read_config(config)
    if epochs is not None:
        settings['training']['epochs'] = epochs
    if seed is not None:
        settings['training']['seed'] = seed
    if settings['training']['epochs'] < 1:
        raise ValueError('epochs must be positive')
    device = choose_device(device)
    torch.set_num_threads(settings['training'].get('threads', 4))
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    source_hash = file_sha256(data)
    train_indices = np.flatnonzero(arrays['splits'] == 'train')
    validation_indices = np.flatnonzero(arrays['splits'] == 'validation')
    metadata = MetadataEncoder.fit(arrays, train_indices)
    write_json(output / 'config.json', settings)
    write_json(output / 'provenance.json', {
        'dataset': str(Path(data).resolve()), 'dataset_sha256': source_hash,
        'data_schema': schema, 'created_utc': datetime.now(timezone.utc).isoformat(),
        'device': str(device), 'gpu': torch.cuda.get_device_name(device) if device.type == 'cuda' else None,
        'torch_version': str(torch.__version__), 'cuda_build': torch.version.cuda,
        'source_sha256': {p.name: file_sha256(p) for p in Path(__file__).parent.glob('*.py')},
        'experimental_validation': False,
    })
    summary = []
    for member in range(members):
        member_seed = int(settings['training']['seed']) + member
        random.seed(member_seed)
        np.random.seed(member_seed)
        torch.manual_seed(member_seed)
        if device.type == 'cuda':
            torch.cuda.manual_seed_all(member_seed)
        cfg, t = settings['model'], settings['training']
        model = SpectralTransformer(cfg, arrays['energy_edges'], len(schema['elements']),
                                    [len(v) + 1 for v in metadata.state['vocabularies']]).to(device)
        optimizer = torch.optim.AdamW(model.parameters(), lr=t['learning_rate'],
                                       weight_decay=t['weight_decay'])
        scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=t['epochs'])
        use_amp = bool(t['amp'] and device.type == 'cuda')
        scaler = torch.amp.GradScaler('cuda', enabled=use_amp)
        loader = make_loader(arrays, train_indices, metadata, t['batch_size'], True, member_seed)
        validation = make_loader(arrays, validation_indices, metadata, t['batch_size'])
        baseline = predict_loader(model, validation, device)
        initial_mse = float(np.square(baseline[0] - baseline[2]).mean())
        checkpoint_path = output / f'member_{member:02d}.pt'
        best, stale = float('inf'), 0
        start = time.perf_counter()
        history = []
        try:
            for epoch in range(1, t['epochs'] + 1):
                model.train()
                total_loss, examples = 0.0, 0
                for features, numeric, categorical, target in loader:
                    features, numeric, categorical, target = [x.to(device, non_blocking=True)
                                                              for x in (features, numeric, categorical, target)]
                    optimizer.zero_grad(set_to_none=True)
                    with torch.autocast(device_type=device.type, dtype=torch.float16, enabled=use_amp):
                        result = model(features, numeric, categorical)
                        predicted = result['fractions'].float()
                        # Fraction epsilon is a training scale, not an instrument detection limit.
                        epsilon = t['fraction_epsilon']
                        absolute = nn.functional.smooth_l1_loss(predicted, target)
                        relative = nn.functional.smooth_l1_loss((predicted + epsilon).log(),
                                                                 (target + epsilon).log())
                        presence = nn.functional.binary_cross_entropy_with_logits(
                            result['presence_logits'].float(), (target > 0).float())
                        loss = absolute + t['relative_weight'] * relative + t['presence_weight'] * presence
                    if not torch.isfinite(loss):
                        raise RuntimeError('Non-finite training loss')
                    scaler.scale(loss).backward()
                    scaler.unscale_(optimizer)
                    nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                    scaler.step(optimizer)
                    scaler.update()
                    total_loss += float(loss.detach()) * len(target)
                    examples += len(target)
                scheduler.step()
                pred, prob, actual = predict_loader(model, validation, device)
                validation_mse = float(np.square(pred - actual).mean())
                if not np.isfinite(validation_mse):
                    raise RuntimeError('Non-finite validation prediction')
                record = {'member': member, 'epoch': epoch,
                          'training_loss': total_loss / examples,
                          'validation_mse': validation_mse,
                          'validation_mae_wt_percent': float(np.abs(pred - actual).mean() * 100),
                          'elapsed_seconds': time.perf_counter() - start}
                history.append(record)
                print(json.dumps(record), flush=True)
                with (output / 'history.jsonl').open('a') as handle:
                    handle.write(json.dumps(record) + '\n')
                if validation_mse < best:
                    best, stale = validation_mse, 0
                    checkpoint = {
                        'format_version': 1, 'model_config': copy.deepcopy(cfg),
                        'model_state': {k: v.detach().cpu() for k, v in model.state_dict().items()},
                        'optimizer_state': optimizer.state_dict(),
                        'scheduler_state': scheduler.state_dict(), 'scaler_state': scaler.state_dict(),
                        'metadata_encoder': metadata.state,
                        'energy_edges': arrays['energy_edges'].tolist(),
                        'elements': schema['elements'], 'data_kind': schema['kind'],
                        'dataset_sha256': source_hash, 'epoch': epoch, 'seed': member_seed,
                        'validation_mse': best, 'experimental_validation': False,
                        'training_configuration': copy.deepcopy(settings),
                    }
                    _atomic_checkpoint(checkpoint_path, checkpoint)
                else:
                    stale += 1
                if stale >= t['patience']:
                    break
            summary.append({'member': member, 'checkpoint': checkpoint_path.name,
                            'checkpoint_sha256': file_sha256(checkpoint_path),
                            'parameters': sum(p.numel() for p in model.parameters()),
                            'initial_validation_mse': initial_mse, 'best_validation_mse': best,
                            'epochs_completed': len(history), 'seconds': time.perf_counter() - start})
        except BaseException as error:
            write_json(output / 'FAILED.json', {'error': str(error), 'member': member})
            raise
    result = {'status': 'complete', 'members': summary, 'data_kind': schema['kind'],
              'experimental_validation': False,
              'test_split_evaluated': False, 'calibration_split_used': False}
    write_json(output / 'TRAINING_COMPLETE.json', result)
    return result


def load_checkpoint(path, device):
    checkpoint = torch.load(path, map_location='cpu', weights_only=True)
    if checkpoint.get('format_version') != 1:
        raise ValueError('Unsupported checkpoint format')
    encoder = MetadataEncoder(checkpoint['metadata_encoder'])
    model = SpectralTransformer(checkpoint['model_config'], checkpoint['energy_edges'],
                                len(checkpoint['elements']),
                                [len(v) + 1 for v in encoder.state['vocabularies']])
    model.load_state_dict(checkpoint['model_state'])
    return model.to(device).eval(), encoder, checkpoint


def predict_dataset(checkpoints, data, split='test', device='auto'):
    if not checkpoints:
        raise ValueError('At least one checkpoint is required')
    checkpoint_hashes = [file_sha256(path) for path in checkpoints]
    if len(set(checkpoint_hashes)) != len(checkpoint_hashes):
        raise ValueError('Duplicate checkpoints do not form an independent ensemble')
    arrays, schema = load_dataset(data)
    device = choose_device(device)
    indices = np.flatnonzero(arrays['splits'] == split)
    predictions, probabilities, hashes = [], [], []
    for path, checkpoint_hash in zip(checkpoints, checkpoint_hashes):
        model, encoder, checkpoint = load_checkpoint(path, device)
        if (checkpoint['elements'] != schema['elements'] or
                not np.array_equal(checkpoint['energy_edges'], arrays['energy_edges']) or
                checkpoint['data_kind'] != schema['kind']):
            raise ValueError('Dataset vocabulary, energy grid and kind must match the checkpoint')
        # Frozen split membership is meaningful only for the exact training dataset.
        if checkpoint['dataset_sha256'] != file_sha256(data):
            raise ValueError('Use the exact frozen training dataset for split evaluation/calibration')
        pred, prob, actual = predict_loader(model, make_loader(arrays, indices, encoder), device)
        predictions.append(pred)
        probabilities.append(prob)
        hashes.append(checkpoint_hash)
        del model
    return (np.stack(predictions), np.stack(probabilities), actual,
            arrays['group_keys'][indices], schema, hashes)


def evaluate(checkpoints, data, output, split='test', device='auto'):
    pred, prob, target, groups, schema, hashes = predict_dataset(checkpoints, data, split, device)
    result = metrics(pred.mean(axis=0), prob.mean(axis=0), target, schema['elements'])
    result.update({'split': split, 'composition_groups': len(set(groups.tolist())),
                   'data_kind': schema['kind'], 'checkpoint_sha256': hashes,
                   'experimental_validation': False,
                   'presence_threshold_note': '0.5 is an uncalibrated diagnostic, not a detection limit'})
    write_json(output, result)
    return result
