#!/usr/bin/env python3
"""
QR Code Extractor CLI

Command-line interface for extracting QR codes from images.
This is a convenience wrapper that imports from the de_onderbuik.extractors module.

Usage:
    python qr_extractor_cli.py extract image.jpg
    python qr_extractor_cli.py batch images/
    python qr_extractor_cli.py test

Author: Local Pulse Team
"""

import sys
from pathlib import Path

# Add the project root to Python path to enable imports
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from de_onderbuik.extractors.qr_extractor import main

if __name__ == '__main__':
    main()
