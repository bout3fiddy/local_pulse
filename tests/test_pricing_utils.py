"""
Comprehensive Test Suite for Pricing Utilities

Purpose:
    Tests the normalize_pricing function to ensure proper handling of
    various pricing formats and edge cases, including null value removal.

Test Coverage:
    - Free events
    - Single price (amount)
    - Price ranges (min/max)
    - Details-only pricing
    - String pricing
    - List pricing
    - Null value removal
    - Edge cases (empty dicts, None, invalid types)
"""

import pytest

from apps.enrichment.utils.pricing_utils import normalize_pricing


class TestNormalizePricing:
    """Test suite for normalize_pricing function."""
    
    def test_free_event(self):
        """Test free event pricing."""
        pricing = {"free": True}
        result = normalize_pricing(pricing)
        assert result == {"free": True}
    
    def test_free_event_with_currency(self):
        """Test free event with currency preserved."""
        pricing = {"free": True, "currency": "€"}
        result = normalize_pricing(pricing)
        assert result == {"free": True, "currency": "€"}
    
    def test_free_event_with_null_values(self):
        """Test free event with null values removed."""
        pricing = {"free": True, "min": None, "max": None, "amount": None}
        result = normalize_pricing(pricing)
        assert result == {"free": True}
        assert "min" not in result
        assert "max" not in result
        assert "amount" not in result
    
    def test_single_amount(self):
        """Test single price amount."""
        pricing = {"amount": 10, "currency": "€"}
        result = normalize_pricing(pricing)
        assert result == {"amount": 10, "currency": "€"}
    
    def test_single_amount_with_null_values(self):
        """Test single amount with null min/max removed."""
        pricing = {"amount": 10, "currency": "€", "min": None, "max": None}
        result = normalize_pricing(pricing)
        assert result == {"amount": 10, "currency": "€"}
        assert "min" not in result
        assert "max" not in result
    
    def test_price_range(self):
        """Test price range (min/max)."""
        pricing = {"min": 5, "max": 10, "currency": "€"}
        result = normalize_pricing(pricing)
        assert result == {"min": 5, "max": 10, "currency": "€"}
    
    def test_price_range_with_null_amount(self):
        """Test price range with null amount removed."""
        pricing = {"min": 5, "max": 10, "currency": "€", "amount": None}
        result = normalize_pricing(pricing)
        assert result == {"min": 5, "max": 10, "currency": "€"}
        assert "amount" not in result
    
    def test_price_range_with_one_null(self):
        """Test price range where one value is null - should not include range."""
        pricing = {"min": 5, "max": None, "currency": "€"}
        result = normalize_pricing(pricing)
        # Should not include min/max if one is null
        assert "min" not in result
        assert "max" not in result
        assert result.get("currency") == "€"
    
    def test_details_only(self):
        """Test details-only pricing."""
        pricing = {"details": "Donation based meal and workshops"}
        result = normalize_pricing(pricing)
        assert result == {"details": "Donation based meal and workshops"}
    
    def test_details_with_null_values(self):
        """Test details with null values removed."""
        pricing = {
            "details": "Donation based meal and workshops",
            "min": None,
            "max": None,
            "amount": None,
            "free": False
        }
        result = normalize_pricing(pricing)
        assert result == {"details": "Donation based meal and workshops"}
        assert "min" not in result
        assert "max" not in result
        assert "amount" not in result
        assert "free" not in result
    
    def test_combined_amount_and_details(self):
        """Test amount with details."""
        pricing = {"amount": 10, "currency": "€", "details": "Includes meal"}
        result = normalize_pricing(pricing)
        assert result == {"amount": 10, "currency": "€", "details": "Includes meal"}
    
    def test_combined_range_and_details(self):
        """Test price range with details."""
        pricing = {"min": 5, "max": 10, "currency": "€", "details": "Early bird discount"}
        result = normalize_pricing(pricing)
        assert result == {"min": 5, "max": 10, "currency": "€", "details": "Early bird discount"}
    
    def test_string_pricing(self):
        """Test string pricing converted to details."""
        pricing = "Free entry"
        result = normalize_pricing(pricing)
        assert result == {"details": "Free entry"}
    
    def test_empty_string_pricing(self):
        """Test empty string pricing."""
        pricing = ""
        result = normalize_pricing(pricing)
        assert result == {}
    
    def test_whitespace_string_pricing(self):
        """Test whitespace-only string pricing."""
        pricing = "   "
        result = normalize_pricing(pricing)
        assert result == {}
    
    def test_list_pricing(self):
        """Test list pricing converted to details."""
        pricing = ["€10", "€15", "€20"]
        result = normalize_pricing(pricing)
        assert result == {"details": "€10, €15, €20"}
    
    def test_list_pricing_with_none(self):
        """Test list pricing with None values filtered."""
        pricing = ["€10", None, "€20"]
        result = normalize_pricing(pricing)
        assert result == {"details": "€10, €20"}
    
    def test_empty_list_pricing(self):
        """Test empty list pricing."""
        pricing = []
        result = normalize_pricing(pricing)
        assert result == {}
    
    def test_none_pricing(self):
        """Test None pricing."""
        pricing = None
        result = normalize_pricing(pricing)
        assert result == {}
    
    def test_empty_dict_pricing(self):
        """Test empty dict pricing."""
        pricing = {}
        result = normalize_pricing(pricing)
        assert result == {}
    
    def test_dict_with_all_null_values(self):
        """Test dict with all null values."""
        pricing = {
            "min": None,
            "max": None,
            "amount": None,
            "free": False,
            "currency": None
        }
        result = normalize_pricing(pricing)
        assert result == {}
    
    def test_dict_with_only_false_free(self):
        """Test dict with only free=False (should be removed)."""
        pricing = {"free": False}
        result = normalize_pricing(pricing)
        assert result == {}
    
    def test_invalid_type(self):
        """Test invalid type (should return empty dict)."""
        pricing = 12345
        result = normalize_pricing(pricing)
        assert result == {}
    
    def test_details_empty_string(self):
        """Test details that is empty string (should be removed)."""
        pricing = {"details": ""}
        result = normalize_pricing(pricing)
        assert result == {}
    
    def test_details_whitespace_only(self):
        """Test details that is whitespace only (should be removed)."""
        pricing = {"details": "   "}
        result = normalize_pricing(pricing)
        assert result == {}
    
    def test_real_world_null_case(self):
        """Test the actual bug case: min and max are null."""
        pricing = {
            "max": None,
            "min": None,
            "free": False,
            "currency": "€",
            "details": "Donation based meal and workshops"
        }
        result = normalize_pricing(pricing)
        assert result == {"details": "Donation based meal and workshops", "currency": "€"}
        assert "min" not in result
        assert "max" not in result
        assert "free" not in result
    
    def test_zero_amount(self):
        """Test zero amount (should be preserved)."""
        pricing = {"amount": 0, "currency": "€"}
        result = normalize_pricing(pricing)
        assert result == {"amount": 0, "currency": "€"}
    
    def test_zero_min_max(self):
        """Test zero min/max (should be preserved)."""
        pricing = {"min": 0, "max": 0, "currency": "€"}
        result = normalize_pricing(pricing)
        assert result == {"min": 0, "max": 0, "currency": "€"}
