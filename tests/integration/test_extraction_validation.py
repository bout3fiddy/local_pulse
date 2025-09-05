#!/usr/bin/env python3
"""Test LangExtract with correct API usage."""

import langextract as lx
from langextract import ExampleData
from pydantic import BaseModel, Field
from typing import Optional, List

# Define a test schema
class EventSchema(BaseModel):
    name: str = Field(..., description="Name of the event")
    venue: Optional[str] = Field(None, description="Venue location")
    date: Optional[str] = Field(None, description="Event date")

# Create examples
examples = [
    ExampleData(
        text="Jazz Night at Paradiso on March 22",
        schema=EventSchema,
        output=EventSchema(
            name="Jazz Night",
            venue="Paradiso",
            date="March 22"
        )
    )
]

# Test text
text = "Electronic Festival at Melkweg on April 15"

print("Testing LangExtract with examples...\n")

# Try extract with examples
try:
    print("Trying extract with ExampleData:")
    result = lx.extract(
        text,
        examples=examples,
        model_id="gemini-2.0-flash-latest"
    )
    print(f"Success! Result: {result}")
    if hasattr(result, 'extracted'):
        print(f"Extracted: {result.extracted}")
except Exception as e:
    print(f"Error: {e}")
    import traceback
    traceback.print_exc()
