import csv
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

from xrf_ai.data import (load_dataset, make_demo, prepare_clean, prepare_noisy,
                         save_records, validate_arrays)
from xrf_ai.preprocess import edges_from_centers, rebin_counts
from xrf_ai.schema import composition, composition_key, input_metadata


class DataIntegrityTests(unittest.TestCase):
    def test_aliases_preserve_mass_and_reject_unknown_materials(self):
        self.assertEqual(composition({'Fe': .4, 'G4_Fe': .1, 'G4_Cu': .5}), {'Cu': .5, 'Fe': .5})
        self.assertEqual(composition_key({'G4_Fe': .5, 'Cu': .5}),
                         composition_key({'Cu': .5, 'Fe': .5}))
        with self.assertRaises(ValueError):
            composition({'G4_STAINLESS-STEEL': 1})
        with self.assertRaises(ValueError):
            composition({'Fe': .5})

    def test_alignment_preserves_counts_and_missing_coverage(self):
        counts, coverage, retained = rebin_counts([10, 20], [1, 2, 3], [0, 1, 1.5, 2, 3, 4])
        np.testing.assert_allclose(counts, [0, 5, 5, 20, 0])
        np.testing.assert_allclose(coverage, [0, 1, 1, 1, 0])
        self.assertEqual(retained, 1)
        partial, _, fraction = rebin_counts([10, 20], [1, 2, 3], [1.5, 2, 2.5])
        self.assertAlmostEqual(float(partial.sum()), 15)
        self.assertAlmostEqual(fraction, .5)
        with self.assertRaises(ValueError):
            rebin_counts([-1, 2], [1, 2, 3], [1, 2, 3])

    def test_composition_derived_metadata_is_excluded(self):
        a = input_metadata({'tube_kV': 50, 'detector_material': 'G4_Si'})
        b = input_metadata({'tube_kV': 50, 'detector_material': 'G4_Si',
                            'sample_thickness_mm': 1.23, 'sample_composition': {'Au': 1},
                            'thickness_limiting_element': 'Au', 'simulation_id': 42})
        np.testing.assert_allclose(a[0], b[0], equal_nan=True)
        self.assertEqual(a[1], b[1])

    def test_grouped_variants_cannot_cross_splits_or_overwrite_data(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'demo.npz'
            make_demo(path, groups=48, variants=3, bins=128)
            arrays, _ = load_dataset(path)
            for field in ('parent_ids', 'group_keys'):
                for key in set(arrays[field]):
                    self.assertEqual(len(set(arrays['splits'][arrays[field] == key])), 1)
            original = path.read_bytes()
            with self.assertRaises(FileExistsError):
                make_demo(path, groups=48)
            self.assertEqual(path.read_bytes(), original)
            # Deliberately move one variant of a parent into another split.
            parent = arrays['parent_ids'][0]
            indices = np.flatnonzero(arrays['parent_ids'] == parent)
            arrays['splits'][indices[0]] = ('train' if arrays['splits'][indices[0]] != 'train' else 'test')
            with self.assertRaisesRegex(ValueError, 'leakage'):
                validate_arrays(arrays)

    def test_inconsistent_parent_labels_are_refused(self):
        records = []
        for i in range(8):
            records.append({'id': str(i), 'parent_id': 'same-specimen' if i < 2 else str(i),
                            'composition': {'Fe': (i + 1) / 10, 'Cu': 1 - (i + 1) / 10},
                            'counts': np.ones(16), 'coverage': np.ones(16)})
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, 'conflicting'):
                save_records(records, Path(directory) / 'bad.npz', np.arange(17), 'measured_counts')

    def test_clean_and_noise_campaign_adapters(self):
        try:
            import h5py
        except ImportError:
            self.skipTest('h5py is needed only for preparation on management')
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            clean_path, noisy_path = root / 'shard_0.h5', root / 'noisy.h5'
            jobs = []
            with h5py.File(clean_path, 'w') as clean, h5py.File(noisy_path, 'w') as noisy:
                noisy.attrs['processing_completed'] = True
                for index in range(8):
                    name = f'/simulations/simulation_id_{index}'
                    group = clean.create_group(name)
                    group.attrs.update(completed=True, beam_on=100, spectrum_yield=.03, spectrum_se=.001)
                    parameters = {'sample_composition': json.dumps({'G4_Fe': (index + 1)/10,
                                                                       'Cu': 1 - (index + 1)/10}),
                                  'tube_kV': 50, 'thickness_limiting_element': 'Fe'}
                    group.create_dataset('parameter_json', data=json.dumps(parameters))
                    group.create_dataset('geant4_parameters_json', data='{}')
                    for key, value in {'Energy': [2., 4.], 'Weight': [1., 2.],
                                       'EventId': np.array([0, 1], dtype=np.int64)}.items():
                        group.create_dataset('events/' + key, data=value)
                    for variant in range(2):
                        noisy_group = name + f'/noise_{variant}'
                        result = noisy.create_group(noisy_group)
                        result.attrs.update(completed=True, live_time_s=10., noise_seed=variant)
                        result.create_dataset('spectrum_counts', data=np.arange(1, 17))
                        result.create_dataset('energy_kev', data=np.arange(16) + .5)
                        jobs.append({'clean_h5': str(clean_path), 'clean_group': name,
                                     'noisy_h5': str(noisy_path), 'noisy_group': noisy_group})
            edges = np.linspace(0, 16, 33)
            prepare_clean(root, root / 'clean.npz', edges)
            arrays, schema = load_dataset(root / 'clean.npz')
            self.assertEqual(schema['kind'], 'clean_yield')
            np.testing.assert_allclose(arrays['counts'].sum(axis=1), .03)
            manifest = root / 'noise_manifest.csv'
            with manifest.open('w', newline='') as handle:
                writer = csv.DictWriter(handle, fieldnames=list(jobs[0]))
                writer.writeheader()
                writer.writerows(jobs)
            prepare_noisy(manifest, root / 'counts.npz', edges)
            arrays, schema = load_dataset(root / 'counts.npz')
            self.assertEqual(schema['kind'], 'simulated_counts')
            self.assertEqual(len(arrays['counts']), 16)
            np.testing.assert_allclose(arrays['counts'].sum(axis=1), np.arange(1, 17).sum())


if __name__ == '__main__':
    unittest.main()
