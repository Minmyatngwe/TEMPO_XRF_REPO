import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

TORCH = importlib.util.find_spec('torch') is not None


@unittest.skipUnless(TORCH, 'Run model tests on the GPU host with PyTorch installed')
class ModelContractTests(unittest.TestCase):
    def setUp(self):
        import torch
        torch.set_num_threads(2)

    def test_missing_metadata_and_partial_coverage_have_finite_gradients(self):
        import torch
        from xrf_ai.model import MetadataEncoder, SpectralTransformer
        from xrf_ai.preprocess import spectral_features
        from xrf_ai.schema import CATEGORICAL_FIELDS, NUMERIC_FIELDS
        numeric = np.full((3, len(NUMERIC_FIELDS)), np.nan, dtype=np.float32)
        categories = np.full((3, len(CATEGORICAL_FIELDS)), '')
        counts = np.zeros((3, 64), dtype=np.float32)
        counts[:, 8:24] = np.arange(1, 17)
        coverage = np.zeros_like(counts)
        coverage[:, 8:24] = 1
        arrays = {'numeric': numeric, 'categorical': categories, 'counts': counts}
        encoder = MetadataEncoder.fit(arrays, np.array([0, 1]))
        n, c = encoder.transform(numeric, categories, counts)
        model = SpectralTransformer({'d_model': 32, 'depth': 2, 'heads': 4,
                                     'ff_multiplier': 2, 'patch_size': 8, 'dropout': 0},
                                    np.linspace(0, 16, 65), 3, [1] * len(CATEGORICAL_FIELDS))
        result = model(torch.from_numpy(spectral_features(counts, coverage)),
                       torch.from_numpy(n), torch.from_numpy(c))
        fractions = result['fractions']
        self.assertTrue(torch.isfinite(fractions).all())
        torch.testing.assert_close(fractions.sum(dim=1), torch.ones(3))
        loss = -fractions[:, 0].log().mean() + result['presence_logits'].square().mean()
        loss.backward()
        self.assertTrue(all(torch.isfinite(p.grad).all() for p in model.parameters() if p.grad is not None))
        # Cloned attention layers must not start with identical projection matrices.
        self.assertFalse(torch.equal(model.encoder.layers[0].self_attn.in_proj_weight,
                                     model.encoder.layers[1].self_attn.in_proj_weight))

    def test_scaling_and_vocabularies_use_training_subset_only(self):
        from xrf_ai.data import load_dataset, make_demo
        from xrf_ai.model import MetadataEncoder
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'data.npz'
            make_demo(path, groups=24, variants=1, bins=64)
            arrays, _ = load_dataset(path)
            train = np.flatnonzero(arrays['splits'] == 'train')
            other = np.flatnonzero(arrays['splits'] != 'train')
            first = MetadataEncoder.fit(arrays, train).state
            arrays['numeric'][other, 0] = 10000
            arrays['categorical'] = arrays['categorical'].astype('U40')
            arrays['categorical'][other, 0] = 'UNSEEN_MATERIAL'
            second = MetadataEncoder.fit(arrays, train).state
            self.assertEqual(first, second)

    def test_clean_yield_training_requires_explicit_research_override(self):
        from xrf_ai.data import make_demo
        from xrf_ai.training import train
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            make_demo(root / 'demo.npz', groups=16, variants=1, bins=64)
            with np.load(root / 'demo.npz', allow_pickle=False) as source:
                arrays = {k: source[k] for k in source.files}
            schema = json.loads(str(arrays['schema_json']))
            schema['kind'] = 'clean_yield'
            arrays['schema_json'] = np.asarray(json.dumps(schema))
            np.savez_compressed(root / 'clean.npz', **arrays)
            with self.assertRaisesRegex(ValueError, 'not measurements'):
                train(root / 'clean.npz', root / 'run', config='smoke', device='cpu', epochs=1)
            self.assertFalse((root / 'run').exists())


if __name__ == '__main__':
    unittest.main()
