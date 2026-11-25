"""Local spectral features plus an instrument-conditioned transformer encoder."""
import numpy as np
import torch
from torch import nn

from .schema import CATEGORICAL_FIELDS, NUMERIC_FIELDS


class MetadataEncoder:
    """Fit scaling and categorical vocabularies exclusively on training records."""
    def __init__(self, state):
        self.state = state

    @classmethod
    def fit(cls, arrays, train):
        raw = arrays['numeric'][train].astype(np.float64)
        transformed = np.sign(raw) * np.log1p(np.abs(raw))
        valid = np.isfinite(transformed)
        number = np.maximum(valid.sum(axis=0), 1)
        mean = np.where(valid, transformed, 0).sum(axis=0) / number
        variance = np.where(valid, (transformed - mean)**2, 0).sum(axis=0) / number
        std = np.maximum(np.sqrt(variance), 1e-3)
        low, high = [], []
        for column in raw.T:
            finite = column[np.isfinite(column)]
            low.append(float(finite.min()) if len(finite) else None)
            high.append(float(finite.max()) if len(finite) else None)
        logs = np.log1p(arrays['counts'][train].sum(axis=1).astype(np.float64))
        vocabularies = []
        for column in arrays['categorical'][train].T:
            values = sorted(set(column.tolist()) - {''})
            vocabularies.append({value: index + 1 for index, value in enumerate(values)})
        return cls({'mean': mean.tolist(), 'std': std.tolist(),
                    'raw_min': low, 'raw_max': high,
                    'count_mean': float(logs.mean()),
                    'count_std': max(float(logs.std()), 0.1),
                    'vocabularies': vocabularies})

    def transform(self, numeric, categorical, counts):
        raw = np.asarray(numeric, dtype=np.float64)
        known = np.isfinite(raw)
        transformed = np.sign(raw) * np.log1p(np.abs(raw))
        normalized = (transformed - np.asarray(self.state['mean'])) / self.state['std']
        normalized = np.clip(np.where(known, normalized, 0), -10, 10)
        logs = np.log1p(np.asarray(counts).sum(axis=1).astype(np.float64))
        global_count = (logs - self.state['count_mean']) / self.state['count_std']
        numbers = np.concatenate((normalized, known.astype(float),
                                  np.clip(global_count[:, None], -10, 10)), axis=1)
        categories = np.zeros((len(raw), len(CATEGORICAL_FIELDS)), dtype=np.int64)
        for index, vocabulary in enumerate(self.state['vocabularies']):
            categories[:, index] = [vocabulary.get(str(value), 0)
                                     for value in categorical[:, index]]
        return numbers.astype(np.float32), categories

    def input_flags(self, numeric, categorical):
        flags = []
        for index, field in enumerate(NUMERIC_FIELDS):
            value = float(numeric[index])
            low, high = self.state['raw_min'][index], self.state['raw_max'][index]
            if not np.isfinite(value):
                if low is not None:
                    flags.append('missing_setting:' + field)
            elif low is None:
                flags.append('setting_not_seen_in_training:' + field)
            elif value < low - 1e-5 * max(1, abs(low)) or value > high + 1e-5 * max(1, abs(high)):
                flags.append('setting_outside_training_range:' + field)
        for index, field in enumerate(CATEGORICAL_FIELDS):
            value = str(categorical[index])
            if value and value not in self.state['vocabularies'][index]:
                flags.append('unseen_material:' + field + '=' + value)
            elif not value and self.state['vocabularies'][index]:
                flags.append('missing_setting:' + field)
        return flags


class SpectralTransformer(nn.Module):
    def __init__(self, config, edges, elements, category_sizes):
        super().__init__()
        width = int(config['d_model'])
        patch = int(config['patch_size'])
        heads = int(config['heads'])
        if (width <= 0 or heads <= 0 or patch <= 0 or int(config['depth']) <= 0 or
                int(config['ff_multiplier']) <= 0 or not 0 <= float(config['dropout']) < 1):
            raise ValueError('Invalid transformer configuration')
        if width % heads or (len(edges) - 1) % patch:
            raise ValueError('Model width must divide into heads and channel count into patches')
        self.patch_size = patch
        self.stem = nn.Sequential(
            nn.Conv1d(3, 32, kernel_size=5, padding=2), nn.GELU(),
            nn.Conv1d(32, width, kernel_size=patch, stride=patch),
        )
        centers = (np.asarray(edges[:-1]) + np.asarray(edges[1:])) / 2
        energy = torch.tensor(centers.reshape(-1, patch).mean(axis=1), dtype=torch.float32)
        phase = energy[:, None] / 10 * torch.tensor([1., 2., 4., 8.])[None, :]
        encoding = torch.cat((energy[:, None] / 160, phase.sin(), phase.cos()), dim=1)
        self.register_buffer('energy_encoding', encoding)
        self.energy_projection = nn.Linear(9, width)
        self.material_embeddings = nn.ModuleList([
            nn.Embedding(size, 16, padding_idx=0) for size in category_sizes
        ])
        metadata_width = 2 * len(NUMERIC_FIELDS) + 1 + 16 * len(category_sizes)
        self.metadata_projection = nn.Sequential(nn.Linear(metadata_width, width),
                                                  nn.GELU(), nn.Linear(width, width))
        self.cls = nn.Parameter(torch.randn(1, 1, width) * 0.02)
        layer = nn.TransformerEncoderLayer(
            d_model=width, nhead=int(config['heads']),
            dim_feedforward=width * int(config['ff_multiplier']),
            dropout=float(config['dropout']), batch_first=True, norm_first=True,
            activation='gelu',
        )
        self.encoder = nn.TransformerEncoder(
            layer, num_layers=int(config['depth']), norm=nn.LayerNorm(width),
            enable_nested_tensor=False,
        )
        self.composition_head = nn.Linear(width, elements)
        self.presence_head = nn.Linear(width, elements)
        self.apply(self._initialize)
        # Encoder layers are cloned by PyTorch; independently initialize attention projections.
        for module in self.modules():
            if isinstance(module, nn.MultiheadAttention):
                nn.init.xavier_uniform_(module.in_proj_weight)
                nn.init.zeros_(module.in_proj_bias)

    @staticmethod
    def _initialize(module):
        if isinstance(module, nn.Linear):
            nn.init.xavier_uniform_(module.weight)
            if module.bias is not None:
                nn.init.zeros_(module.bias)
        elif isinstance(module, nn.Embedding):
            nn.init.normal_(module.weight, std=0.02)
            with torch.no_grad():
                module.weight[0].zero_()

    def forward(self, features, numeric, categorical):
        batch = len(features)
        patch_tokens = self.stem(features).transpose(1, 2)
        patch_tokens = patch_tokens + self.energy_projection(self.energy_encoding)[None, :, :]
        materials = [embedding(categorical[:, index])
                     for index, embedding in enumerate(self.material_embeddings)]
        metadata = self.metadata_projection(torch.cat([numeric, *materials], dim=1))[:, None, :]
        tokens = torch.cat((self.cls.expand(batch, -1, -1), metadata, patch_tokens), dim=1)
        covered = features[:, 2, :].reshape(batch, -1, self.patch_size).sum(dim=-1) > 0
        padding = torch.cat((torch.zeros(batch, 2, device=features.device, dtype=torch.bool),
                             ~covered), dim=1)
        representation = self.encoder(tokens, src_key_padding_mask=padding)[:, 0, :]
        return {'fractions': self.composition_head(representation).softmax(dim=-1),
                'presence_logits': self.presence_head(representation)}
