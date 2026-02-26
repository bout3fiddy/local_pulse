"""Tests for path security utilities."""

import pytest

from local_pulse.shared.path_utils import normalize_storage_key, validate_path_component


def test_normalize_storage_key_blocks_encoded_traversal() -> None:
    with pytest.raises(ValueError, match="path traversal"):
        normalize_storage_key("%2e%2e/secret.txt")


def test_normalize_storage_key_allows_simple_paths() -> None:
    assert normalize_storage_key("accepted/poster.jpg") == "accepted/poster.jpg"


def test_normalize_storage_key_rejects_empty_values() -> None:
    with pytest.raises(ValueError, match="non-empty string"):
        normalize_storage_key("")


def test_normalize_storage_key_rejects_null_bytes() -> None:
    with pytest.raises(ValueError, match="null byte"):
        normalize_storage_key("safe\0path")


def test_normalize_storage_key_rejects_absolute_paths() -> None:
    with pytest.raises(ValueError, match="path traversal"):
        normalize_storage_key("/etc/passwd")


def test_normalize_storage_key_rejects_parent_segments() -> None:
    with pytest.raises(ValueError, match="path traversal"):
        normalize_storage_key("../secret.txt")


def test_normalize_storage_key_normalizes_segments() -> None:
    with pytest.raises(ValueError, match="path traversal"):
        normalize_storage_key("uploads/../posters/file.jpg")


def test_validate_path_component_accepts_safe_component() -> None:
    assert validate_path_component("poster.jpg") is True


def test_validate_path_component_rejects_empty_component() -> None:
    assert validate_path_component("") is False


def test_validate_path_component_rejects_nested_paths() -> None:
    assert validate_path_component("folder/poster.jpg") is False


def test_validate_path_component_rejects_traversal() -> None:
    assert validate_path_component("..") is False
