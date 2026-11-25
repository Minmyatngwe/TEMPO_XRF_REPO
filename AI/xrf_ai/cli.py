"""CLI keeps imports lazy: CPU preparation requires NumPy/h5py, not PyTorch."""
import argparse
import json
from pathlib import Path

import numpy as np


def parser():
    root = argparse.ArgumentParser(prog='python -m xrf_ai', description='XRF composition transformer')
    sub = root.add_subparsers(dest='command', required=True)
    for name in ('prepare-clean', 'prepare-noisy', 'prepare-manifest'):
        p = sub.add_parser(name)
        p.add_argument('--input-dir' if name == 'prepare-clean' else '--manifest', required=True)
        p.add_argument('--output', required=True)
        p.add_argument('--bins', type=int, default=4096)
        p.add_argument('--min-energy', type=float, default=0)
        p.add_argument('--max-energy', type=float, default=160)
        p.add_argument('--seed', type=int, default=42)
        if name != 'prepare-manifest':
            p.add_argument('--limit', type=int)
        else:
            p.add_argument('--kind', choices=('measured_counts', 'simulated_counts'), default='measured_counts')
    p = sub.add_parser('demo', help='Generate a toy spectrum dataset for software verification')
    p.add_argument('--output', required=True)
    p.add_argument('--groups', type=int, default=256)
    p.add_argument('--variants', type=int, default=2)
    p.add_argument('--seed', type=int, default=42)
    p.add_argument('--bins', type=int, default=512)
    p.add_argument('--max-energy', type=float, default=20)
    p = sub.add_parser('inspect')
    p.add_argument('--data', required=True)
    p = sub.add_parser('train')
    p.add_argument('--data', required=True)
    p.add_argument('--output', required=True)
    p.add_argument('--config', default='default', help='default, smoke, or a JSON path')
    p.add_argument('--members', type=int, default=1)
    p.add_argument('--device', choices=('auto', 'cuda', 'cpu'), default='auto')
    p.add_argument('--epochs', type=int)
    p.add_argument('--seed', type=int)
    p.add_argument('--allow-clean', action='store_true')
    for name in ('evaluate', 'calibrate'):
        p = sub.add_parser(name)
        p.add_argument('--checkpoints', nargs='+', required=True)
        p.add_argument('--data', required=True)
        p.add_argument('--output', required=True)
        p.add_argument('--device', choices=('auto', 'cuda', 'cpu'), default='auto')
        if name == 'evaluate':
            p.add_argument('--split', choices=('train', 'validation', 'calibration', 'test'), default='test')
        else:
            p.add_argument('--alpha', type=float, default=0.1)
    p = sub.add_parser('predict')
    p.add_argument('--checkpoints', nargs='+', required=True)
    p.add_argument('--spectrum', required=True, help='CSV with energy_kev and counts')
    p.add_argument('--metadata', help='JSON file containing known instrument settings')
    p.add_argument('--calibration')
    p.add_argument('--output', required=True)
    p.add_argument('--device', choices=('auto', 'cuda', 'cpu'), default='auto')
    p.add_argument('--allow-clean', action='store_true', help='Research-only override')
    return root


def main(argv=None):
    arguments = parser().parse_args(argv)
    a = vars(arguments).copy()
    command = a.pop('command')
    if command.startswith('prepare-'):
        from . import data
        bins = a.pop('bins')
        low, high = a.pop('min_energy'), a.pop('max_energy')
        if bins < 16 or not np.isfinite(low + high) or high <= low or (a.get('limit') is not None and a['limit'] < 1):
            raise ValueError('Invalid energy grid or limit')
        a['edges'] = np.linspace(low, high, bins + 1)
        action = {'prepare-clean': data.prepare_clean, 'prepare-noisy': data.prepare_noisy,
                  'prepare-manifest': data.prepare_manifest}[command]
        result = action(**a)
    elif command == 'demo':
        from .data import make_demo
        if a['groups'] < 8 or a['variants'] < 1 or a['bins'] < 16 or a['max_energy'] <= 10:
            raise ValueError('Demo needs >=8 groups, positive variants, >=16 bins, and energy coverage above 10 keV')
        result = make_demo(**a)
    elif command == 'inspect':
        from .data import dataset_summary, file_sha256, load_dataset
        arrays, _ = load_dataset(a['data'])
        result = dataset_summary(arrays)
        result['sha256'] = file_sha256(a['data'])
    elif command in ('train', 'evaluate'):
        from . import training
        result = getattr(training, command)(**a)
    elif command == 'calibrate':
        from .inference import calibrate
        result = calibrate(**a)
    else:
        from .data import write_json
        from .inference import predict_spectrum
        from .preprocess import read_spectrum_csv
        counts, edges = read_spectrum_csv(a.pop('spectrum'))
        metadata_path = a.pop('metadata')
        metadata = json.loads(Path(metadata_path).read_text()) if metadata_path else {}
        destination = a.pop('output')
        result = predict_spectrum(counts=counts, source_edges=edges, metadata=metadata, **a)
        write_json(destination, result)
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
