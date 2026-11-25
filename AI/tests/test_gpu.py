"""Test artifact integrity with temporary local transport; no SSH is used."""
import argparse
from contextlib import redirect_stdout
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


class RemoteArtifactTests(unittest.TestCase):
    def test_source_data_and_checkpoint_roundtrip(self):
        path = Path(__file__).resolve().parents[1] / 'tools' / 'gpu.py'
        spec = importlib.util.spec_from_file_location('test_gpu_tool', path)
        gpu = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(gpu)

        def transport(settings, code, payload=None, capture=True):
            return subprocess.run([sys.executable, '-c', code], input=payload,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  check=True).stdout

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / 'project'
            remote = Path(directory) / 'remote'
            (root / 'xrf_ai').mkdir(parents=True)
            (root / 'xrf_ai' / '__init__.py').write_text('VERSION = 1\n')
            settings = argparse.Namespace(host='local-test', ssh_config=str(root / 'unused'),
                                           remote_root=str(remote))
            with patch.object(gpu, 'ROOT', root), patch.object(gpu, 'STATE', root / '.gpu-state.json'), \
                    patch.object(gpu, 'remote_python', transport), redirect_stdout(io.StringIO()):
                gpu.sync(settings)
                first = json.loads((root / '.gpu-state.json').read_text())
                gpu.sync(settings)
                self.assertEqual(first, json.loads((root / '.gpu-state.json').read_text()))
                source = root / 'input.npz'
                source.write_bytes(b'original dataset')
                settings.file, settings.name = str(source), None
                gpu.push(settings)
                gpu.push(settings)
                source.write_bytes(b'different dataset')
                with self.assertRaises(subprocess.CalledProcessError):
                    gpu.push(settings)
                self.assertEqual((remote / 'data/input.npz').read_bytes(), b'original dataset')
                run = remote / 'runs/pilot'
                run.mkdir(parents=True)
                (run / 'checkpoint.pt').write_bytes(b'checkpoint test payload')
                settings.remote, settings.destination = 'runs/pilot', 'runs/download'
                gpu.fetch(settings)
                self.assertEqual((root / 'runs/download/checkpoint.pt').read_bytes(), b'checkpoint test payload')
                settings.remote = '../outside'
                with self.assertRaises(ValueError):
                    gpu.fetch(settings)
                (Path(first['release']) / 'xrf_ai/__init__.py').write_text('TAMPERED\n')
                with self.assertRaises(subprocess.CalledProcessError):
                    gpu.sync(settings)


if __name__ == '__main__':
    unittest.main()
