"""Shared fixtures for backend facade tests."""

import os

# Set DATABASE_URL before public_runtime modules are imported so that
# module-level get_settings() calls do not raise.
os.environ.setdefault("DATABASE_URL", "postgresql://user:pass@localhost:5432/testdb")
