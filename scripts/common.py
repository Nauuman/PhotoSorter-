"""Shared paths and helpers. Everything the tool writes lives inside this repo:
  dashboard/data/   inventory, thumbnails, labels (what the dashboard reads)
  work/             contact sheets and raw labels (scratch)
Your original photos are only ever read, never changed.

This build is fully local: no third-party web APIs are called, and the only
Python package it needs is Pillow (vendored in vendor/). The perceptual hash
used for near-duplicate detection is implemented here in pure Python, so there
is no numpy/scipy/imagehash dependency.
"""
import json
import math
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "dashboard", "data")
THUMBS = os.path.join(DATA, "thumbs")
WORK = os.path.join(ROOT, "work")
LABELS = os.path.join(WORK, "labels")      # Claude writes one JSON per batch here
CATEGORIES = os.path.join(ROOT, "categories.json")

IMG = {".jpg", ".jpeg", ".png", ".heic", ".heif", ".webp", ".gif", ".bmp", ".tif", ".tiff"}
VID = {".mov", ".mp4", ".m4v", ".3gp", ".avi", ".mkv", ".webm"}


def load(path, default=None):
    if not os.path.exists(path):
        return default
    # Always UTF-8: categories.json and Google Takeout sidecars contain emoji and
    # non-ASCII text. Without this, Windows uses cp1252 and raises UnicodeDecodeError.
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=1, ensure_ascii=False)


def categories():
    cats = load(CATEGORIES)
    keys = [c["key"] for c in cats]
    assert len(keys) == len(set(keys)), "categories.json has duplicate keys"
    for kind in ("photo", "video"):
        assert any(c["kind"] == kind for c in cats), f"categories.json needs at least one {kind} folder"
    return cats


# --- Perceptual hash (pure Python, Pillow only) -----------------------------
# A 64-bit pHash in the spirit of imagehash.phash: downscale to 32x32 grayscale,
# take a 2-D DCT, keep the low-frequency 8x8 block, and threshold each
# coefficient against the block's median. We generate and compare only our own
# hashes, so exact byte-compatibility with imagehash is not required.

_HASH_SIZE = 8
_IMG_SIZE = 32
# Precomputed DCT-II basis: _DCT[u][x] for a 1-D transform of length _IMG_SIZE.
_DCT = [[math.cos((math.pi / _IMG_SIZE) * (x + 0.5) * u) for x in range(_IMG_SIZE)]
        for u in range(_HASH_SIZE)]


def phash(image):
    """Return a 16-hex-character (64-bit) perceptual hash of a Pillow image."""
    im = image.convert("L").resize((_IMG_SIZE, _IMG_SIZE))
    px = list(im.getdata())
    rows = [px[r * _IMG_SIZE:(r + 1) * _IMG_SIZE] for r in range(_IMG_SIZE)]
    # DCT along rows, keeping only the first _HASH_SIZE columns.
    tmp = [[sum(row[x] * _DCT[u][x] for x in range(_IMG_SIZE)) for u in range(_HASH_SIZE)]
           for row in rows]
    # DCT along columns of the reduced matrix.
    block = [[sum(tmp[y][u] * _DCT[v][y] for y in range(_IMG_SIZE)) for u in range(_HASH_SIZE)]
             for v in range(_HASH_SIZE)]
    flat = [block[v][u] for v in range(_HASH_SIZE) for u in range(_HASH_SIZE)]
    ordered = sorted(flat)
    mid = len(ordered) // 2
    median = (ordered[mid] + ordered[mid - 1]) / 2
    bits = 0
    for c in flat:
        bits = (bits << 1) | (1 if c > median else 0)
    return f"{bits:016x}"


def phash_distance(a, b):
    """Hamming distance between two phash hex strings."""
    return bin(int(a, 16) ^ int(b, 16)).count("1")
