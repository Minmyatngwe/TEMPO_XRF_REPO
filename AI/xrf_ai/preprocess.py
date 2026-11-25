"""Count-conserving energy alignment shared by dataset preparation and inference."""
import csv
from pathlib import Path

import numpy as np


def edges_from_centers(centers):
    centers = np.asarray(centers, dtype=np.float64)
    if centers.ndim != 1 or len(centers) < 2 or not np.all(np.isfinite(centers)):
        raise ValueError('Need at least two finite energy centers')
    if np.any(np.diff(centers) <= 0):
        raise ValueError('Energy centers must increase strictly')
    mid = (centers[:-1] + centers[1:]) / 2
    return np.concatenate(([2 * centers[0] - mid[0]], mid,
                           [2 * centers[-1] - mid[-1]]))


def rebin_counts(counts, source_edges, target_edges):
    counts = np.asarray(counts, dtype=np.float64)
    source_edges = np.asarray(source_edges, dtype=np.float64)
    target_edges = np.asarray(target_edges, dtype=np.float64)
    if counts.ndim != 1 or source_edges.shape != (len(counts) + 1,):
        raise ValueError('Energy edges must have exactly one more entry than counts')
    if (target_edges.ndim != 1 or len(target_edges) < 2 or
            not np.all(np.isfinite(source_edges)) or
            not np.all(np.isfinite(target_edges)) or
            np.any(np.diff(source_edges) <= 0) or np.any(np.diff(target_edges) <= 0)):
        raise ValueError('Energy edges must be finite and strictly increasing')
    if not np.all(np.isfinite(counts)) or np.any(counts < 0):
        raise ValueError('Expected finite nonnegative raw counts; background-subtracted negatives are unsupported')
    cumulative = np.concatenate(([0.0], np.cumsum(counts)))
    mapped = np.interp(target_edges, source_edges, cumulative,
                       left=0.0, right=float(cumulative[-1]))
    rebinned = np.maximum(np.diff(mapped), 0)
    overlap = np.maximum(0, np.minimum(target_edges[1:], source_edges[-1]) -
                         np.maximum(target_edges[:-1], source_edges[0]))
    coverage = np.clip(overlap / np.diff(target_edges), 0, 1)
    if rebinned.sum() <= 0:
        raise ValueError('No signal lies inside the configured energy range')
    retained = float(rebinned.sum() / counts.sum())
    return rebinned.astype(np.float32), coverage.astype(np.float32), retained


def spectral_features(counts, coverage):
    counts = np.asarray(counts, dtype=np.float32)
    coverage = np.asarray(coverage, dtype=np.float32)
    total = counts.sum(axis=-1, keepdims=True)
    shape = counts / np.maximum(total, np.finfo(np.float32).tiny) * counts.shape[-1]
    features = np.stack((np.log1p(counts) / 10, np.log1p(shape), coverage), axis=1)
    return np.where(coverage[:, None, :] > 0, features, 0).astype(np.float32)


def read_spectrum_csv(path):
    with Path(path).open(newline='') as handle:
        rows = list(csv.DictReader(handle))
    if not rows or not {'energy_kev', 'counts'}.issubset(rows[0]):
        raise ValueError('Spectrum CSV needs energy_kev and counts columns')
    centers = np.asarray([float(row['energy_kev']) for row in rows])
    counts = np.asarray([float(row['counts']) for row in rows])
    return counts, edges_from_centers(centers)

