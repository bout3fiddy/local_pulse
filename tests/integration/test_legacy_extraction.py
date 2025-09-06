#!/usr/bin/env python3
"""Test LangExtract API to understand correct usage."""

import langextract as lx
from pydantic import BaseModel, Field
from typing import Optional

# Define a test schema
class ExtractionTestSchema(BaseModel):
    name: str = Field(..., description="Name field")
    value: Optional[int] = Field(None, description="Optional value")

# Test text
text = "The name is John and the value is 42"

# Try different API calls
print("Testing LangExtract API...\n")

# Check what functions are available
print("Available functions in lx:")
print([x for x in dir(lx) if not x.startswith('_')])
print()

# Try the basic extract
try:
    print("Trying basic extract:")
    result = lx.extract(text)
    print(f"Success: {result}")
except Exception as e:
    print(f"Error: {e}")

print("\n" + "="*50 + "\n")

# Try with pydantic_model parameter
try:
    print("Trying with pydantic_model:")
    result = lx.extract(text, pydantic_model=TestSchema)
    print(f"Success: {result}")
except Exception as e:
    print(f"Error: {e}")

print("\n" + "="*50 + "\n")

# Try with response_model parameter
try:
    print("Trying with response_model:")
    result = lx.extract(text, response_model=TestSchema)
    print(f"Success: {result}")
except Exception as e:
    print(f"Error: {e}")

print("\n" + "="*50 + "\n")

# Check if we need to use a different method
try:
    print("Checking if there's a schema_extract or similar:")
    if hasattr(lx, 'schema_extract'):
        print("Found lx.schema_extract")
    if hasattr(lx, 'extract_structured'):
        print("Found lx.extract_structured")
    if hasattr(lx, 'extract_schema'):
        print("Found lx.extract_schema")
except Exception as e:
    print(f"Error: {e}")
