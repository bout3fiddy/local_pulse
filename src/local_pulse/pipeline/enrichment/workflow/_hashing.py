"""Deterministic hashing utilities for workflow artifact identity."""

import json
from hashlib import sha256
from typing import Any


def stable_json(value: dict[str, Any]) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


def stable_hash(payload: dict[str, Any]) -> str:
    return sha256(stable_json(payload).encode()).hexdigest()
