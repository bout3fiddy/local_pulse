"""
Pricing Utilities - Normalization and Validation Functions

Purpose:
    Provides utility functions for normalizing and cleaning pricing data
    to ensure consistent storage and display across the application.

Functions:
    - normalize_pricing: Removes null values and normalizes pricing objects
"""

from typing import Any, Dict


def normalize_pricing(pricing: Any) -> Dict[str, Any]:
    """
    Normalize pricing data to a clean dict, removing null values.
    
    Rules:
    - If free is True, return {"free": True}
    - If amount is set (not None), return {"amount": ..., "currency": ...}
    - If min/max are both set (not None), return {"min": ..., "max": ..., "currency": ...}
    - Include details if present and non-empty
    - Remove all keys with None/null values
    
    @param pricing: Pricing data in various formats (dict, string, list, None)
    @type pricing: Any
    @return: Normalized pricing dictionary with null values removed
    @rtype: Dict[str, Any]
    
    @raise ValueError: If pricing is an invalid type that cannot be normalized
    
    Examples:
        >>> normalize_pricing({"free": True})
        {"free": True}
        
        >>> normalize_pricing({"amount": 10, "currency": "€", "min": None, "max": None})
        {"amount": 10, "currency": "€"}
        
        >>> normalize_pricing({"min": 5, "max": 10, "currency": "€", "amount": None})
        {"min": 5, "max": 10, "currency": "€"}
        
        >>> normalize_pricing({"details": "Donation based", "min": None, "max": None})
        {"details": "Donation based"}
        
        >>> normalize_pricing("Free entry")
        {"details": "Free entry"}
        
        >>> normalize_pricing(None)
        {}
    """
    # Handle None
    if pricing is None:
        return {}
    
    # Handle string pricing
    if isinstance(pricing, str):
        if pricing.strip():
            return {"details": pricing.strip()}
        return {}
    
    # Handle list pricing (convert to details)
    if isinstance(pricing, list):
        if pricing:
            details_str = ", ".join(str(item) for item in pricing if item is not None)
            if details_str:
                return {"details": details_str}
        return {}
    
    # Handle dict pricing
    if isinstance(pricing, dict):
        normalized = {}
        
        # If free is True, return just free flag
        if pricing.get("free") is True:
            normalized["free"] = True
            # Still include currency if present
            if pricing.get("currency"):
                normalized["currency"] = pricing["currency"]
            return normalized
        
        # Check for amount (not None)
        amount = pricing.get("amount")
        if amount is not None:
            normalized["amount"] = amount
            if pricing.get("currency"):
                normalized["currency"] = pricing["currency"]
        
        # Check for min/max (both must be not None)
        min_price = pricing.get("min")
        max_price = pricing.get("max")
        if min_price is not None and max_price is not None:
            normalized["min"] = min_price
            normalized["max"] = max_price
            if pricing.get("currency"):
                normalized["currency"] = pricing["currency"]
        
        # Include details if present and non-empty
        details = pricing.get("details")
        if details and isinstance(details, str) and details.strip():
            normalized["details"] = details.strip()
        
        return normalized
    
    # Invalid type - return empty dict
    return {}
