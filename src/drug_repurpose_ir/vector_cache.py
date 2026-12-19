"""Restartable document encoding. Only reuse chunks for identical texts and pinned weights."""

import hashlib
import json
from pathlib import Path

import numpy as np


def encode_chunks(texts, model, destination: Path, settings, chunk_size=256):
    r = settings.retrieval
    device = str(model.device).split(":")[0]
    precision = "float16" if device == "mps" else "float32"
    if precision == "float16":
        model.half()
    key = [r.dense_model, r.dense_revision, r.max_sequence_length, precision, device, r.batch_size]
    # Sorting reduces padding but must never change the snapshot row order.
    order = sorted(range(len(texts)), key=lambda i: (-len(texts[i]), texts[i]))
    destination.mkdir(exist_ok=True, parents=True)
    result = None
    for start in range(0, len(order), chunk_size):
        idx = order[start : start + chunk_size]
        batch = [texts[i] for i in idx]
        fingerprint = hashlib.sha256(json.dumps([key, batch]).encode()).hexdigest()
        path = destination / (fingerprint + ".npy")
        if path.is_file():
            block = np.load(path, allow_pickle=False)
        else:
            block = np.asarray(
                model.encode(
                    batch,
                    batch_size=r.batch_size,
                    normalize_embeddings=True,
                    show_progress_bar=False,
                ),
                dtype=np.float32,
            )
            temp = path.with_suffix(".tmp.npy")
            np.save(temp, block, allow_pickle=False)
            temp.replace(path)
        if len(block) != len(batch) or not np.allclose(
            np.linalg.norm(block, axis=1), 1, atol=0.003
        ):
            raise ValueError(f"Check embedding chunk {path}")
        if result is None:
            result = np.empty((len(texts), block.shape[1]), dtype=np.float32)
        result[idx] = block
        if start % (chunk_size * 4) == 0 or start + len(idx) == len(texts):
            print(f"Encoded {start + len(idx)}/{len(texts)} documents", flush=True)
    return result
