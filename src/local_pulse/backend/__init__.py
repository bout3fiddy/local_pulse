"""Shared backend facade for cross-service domain capabilities.

This package provides stable import surfaces for event queries, URL
construction, serialization, and time utilities.  Consumers inside
``src/local_pulse`` (e.g. MCP) should import from here instead of
reaching into ``local_pulse.public_runtime`` internals.
"""
