"""Tests for path security utilities."""

import pytest

from apps.shared.path_utils import normalize_storage_key


def test_normalize_storage_key_blocks_encoded_traversal() -> None:
    with pytest.raises(ValueError, match="path traversal"):
        normalize_storage_key("%2e%2e/secret.txt")


def test_normalize_storage_key_allows_simple_paths() -> None:
    assert normalize_storage_key("accepted/poster.jpg") == "accepted/poster.jpg"
