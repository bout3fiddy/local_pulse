"""
Prompt templates and prompt-related utilities for Local Pulse

Contains the master prompt template and functions for generating prompts
used in multimodal analysis.

@author: Local Pulse Team
@version: 3.0.0
"""

from typing import Optional
from datetime import datetime


# Master Prompt Template
MASTER_PROMPT_TEMPLATE = """
Current year: {current_year}.

Analyze this event poster image and extract structured event information.
Extract all visible text, dates, locations, prices, and event details.
An image may contain multiple posters; process each event separately.

Return ONLY valid JSON with this exact schema:

{{
  "eventName": "string or null",
  "artists": ["string"],
  "venue": {{
    "name": "string or null", 
    "address": "string or null",
    "locationDetails": "string or null"
  }},
  "date": {{
    "rawText": "string or null",
    "startDate_iso_8601": "YYYY-MM-DD or null",
    "endDate_iso_8601": "YYYY-MM-DD or null"
  }},
  "time": {{
    "rawText": "string or null", 
    "startTime_24h": "HH:MM or null",
    "endTime_24h": "HH:MM or null"
  }},
  "price": {{
    "rawText": "string or null",
    "priceDescription": "string or null",
    "priceRange": ["float or null", "float or null"],
    "currency": "string (ISO 4217) or null",
    "isFree": "boolean"
  }},
  "contactInfo": {{
    "website": "string or null",
    "email": "string or null",
    "phone": "string or null",
    "socialMedia": [
      {{
        "platform": "string or null",
        "handle": "string or null"
      }}
    ]
  }},
  "sponsors": ["string"],
  "qrCodeURL": "string or null",
  "fullExtractedText": "string",
  "detectedLanguage": "string (ISO 639-1) or null",
  "extractionConfidence": "float (0.0 to 1.0)"
}}

Important Rules:
1. Do not deviate from the schema. Use null for any missing information.
2. Focus on accuracy. Extract exactly what you see, but interpret it according to these rules.
3. Infer the Year: Use the {current_year} to resolve dates where the year is not specified. If a date (e.g., "May 10") has already passed in the current year, assume it refers to the next year.
4. Handle Ranges:
    a. For date ranges (e.g., "30 & 31 August"), populate both startDate_iso_8601 and endDate_iso_8601. If it's a single-day event, set both fields to the same date.
    b. For time ranges (e.g., "20:00 - 01:00"), populate startTime_24h and endTime_24h.
    c. For price ranges (e.g., "17-22 euro"), populate the priceRange array (e.g., [17.0, 22.0]).
5. Clean the Data: Remove decorative characters (e.g., '+++', '---', '*') from extracted data like artist names.
6. Differentiate Locations: Use venue.address for formal street addresses. Use venue.locationDetails for descriptive text (e.g., "Behind the palmtree"). Do not put prices or other non-location text in either field.
7. Describe Complex Prices: For conditional pricing (e.g., "Free if you wear a tie, otherwise €2"), set priceDescription to the full rule. Set isFree to true only if entry is unconditionally free.
8. Extract Currency: Identify currency symbols (€, $) or names (euro) and convert them to their three-letter ISO 4217 code (e.g., 'EUR', 'USD'). If no currency is specified, set the field to null.
9. Handle Social Media / URL: Look for social media icons (e.g., Instagram, Facebook) or text. Extract the platform and handle into the socialMedia array. Do not put social media handles in the website field.
"""


def get_master_prompt(current_year: Optional[int] = None) -> str:
    """
    Get the formatted master prompt template.
    
    This function generates the prompt used for multimodal analysis of event posters,
    including the current year for proper date context.
    
    @param current_year: Current year for date validation (defaults to current year)
    @return: Formatted prompt string ready for use with LLM
    """
    if current_year is None:
        current_year = datetime.now().year
    
    return MASTER_PROMPT_TEMPLATE.format(current_year=current_year)


def validate_prompt_template() -> bool:
    """
    Validate that the prompt template is properly formatted.
    
    @return: True if template is valid, False otherwise
    """
    try:
        # Test with a sample year
        test_prompt = get_master_prompt(2024)
        
        # Basic validation checks
        if not test_prompt:
            return False
            
        if "Current year: 2024" not in test_prompt:
            return False
            
        if "eventName" not in test_prompt:
            return False
            
        return True
        
    except Exception:
        return False


def get_prompt_metadata() -> dict:
    """
    Get metadata about the current prompt template.
    
    @return: Dictionary with prompt metadata
    """
    template_lines = MASTER_PROMPT_TEMPLATE.strip().split('\n')
    
    return {
        "template_length": len(MASTER_PROMPT_TEMPLATE),
        "line_count": len(template_lines),
        "has_schema": "eventName" in MASTER_PROMPT_TEMPLATE,
        "has_instructions": "Important:" in MASTER_PROMPT_TEMPLATE,
        "format_placeholders": ["{current_year}"],
        "is_valid": validate_prompt_template()
    }
