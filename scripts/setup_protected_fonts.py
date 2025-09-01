#!/usr/bin/env python3
"""Setup protected fonts directory structure.

This script helps you organize your Berkeley Mono fonts in a protected
directory that won't be committed to Git.

Usage:
    poetry run python scripts/setup_protected_fonts.py
"""

import os
import shutil
from pathlib import Path
import hashlib
import json
import sys


def setup_protected_fonts():
    """Set up protected fonts directory.
    
    Creates a protected directory structure and moves fonts there.
    """
    # Source and destination paths
    source_dir = Path("fonts/250901L8NX359W8L/TX-02-4J26KV9W")
    protected_dir = Path("protected_fonts/berkeley-mono")
    
    # Font files to protect
    font_files = [
        "BerkeleyMono-Regular.woff2",
        "BerkeleyMono-Oblique.woff2",
        "BerkeleyMono-Bold.woff2",
        "BerkeleyMono-Bold-Oblique.woff2"
    ]
    
    print("=" * 60)
    print("Berkeley Mono Font Protection Setup")
    print("=" * 60)
    
    # Check if fonts exist
    if not source_dir.exists():
        print(f"❌ Source directory not found: {source_dir}")
        print("\nPlease ensure your fonts are in the correct location.")
        return False
    
    # Create protected directory
    protected_dir.mkdir(parents=True, exist_ok=True)
    print(f"✅ Created protected directory: {protected_dir}")
    
    # Copy fonts to protected directory
    font_manifest = {}
    for font_file in font_files:
        source_path = source_dir / font_file
        dest_path = protected_dir / font_file
        
        if source_path.exists():
            # Copy file
            shutil.copy2(source_path, dest_path)
            
            # Calculate hash
            with open(dest_path, 'rb') as f:
                file_hash = hashlib.sha256(f.read()).hexdigest()
            
            font_manifest[font_file] = {
                "path": str(dest_path),
                "sha256": file_hash,
                "size": dest_path.stat().st_size
            }
            
            print(f"✅ Protected: {font_file}")
        else:
            print(f"⚠️  Not found: {font_file}")
    
    # Save manifest
    manifest_path = Path(".font_manifest.json")
    with open(manifest_path, 'w') as f:
        json.dump(font_manifest, f, indent=2)
    print(f"\n✅ Manifest saved: {manifest_path}")
    
    # Create README in protected directory
    readme_path = protected_dir / "README.md"
    with open(readme_path, 'w') as f:
        f.write("""# Protected Berkeley Mono Fonts

## ⚠️ IMPORTANT: DO NOT COMMIT THESE FILES

These fonts are licensed and must not be distributed publicly.

## License Information
- License Type: LT-02 Developer Font License
- License Number: 8N61-XYRL-6W9L-J7V4

## Security Notes
1. This directory is listed in .gitignore
2. Fonts are served through authenticated endpoints only
3. Direct file access is blocked

## Usage
The fonts are automatically loaded through the protected API endpoint:
- `/api/fonts/berkeley-mono.css`

Do not reference these files directly in your HTML/CSS.
""")
    print(f"✅ Created README: {readme_path}")
    
    # Update .gitignore if needed
    gitignore_path = Path(".gitignore")
    if gitignore_path.exists():
        with open(gitignore_path, 'r') as f:
            gitignore_content = f.read()
        
        if "protected_fonts/" not in gitignore_content:
            with open(gitignore_path, 'a') as f:
                f.write("\n# Protected fonts directory\nprotected_fonts/\n")
            print("✅ Updated .gitignore")
    
    # Create environment template
    env_template = """
# Font Protection Configuration
ALLOWED_DOMAINS=localhost,yourdomain.com
FONT_SECRET=generate-a-strong-secret-here
"""
    
    env_example_path = Path("FONT_ENV_EXAMPLE.txt")
    with open(env_example_path, 'w') as f:
        f.write(env_template)
    print(f"✅ Created environment template: {env_example_path}")
    
    print("\n" + "=" * 60)
    print("Setup Complete!")
    print("=" * 60)
    print("\n📋 Next Steps:")
    print("1. Add environment variables to your .env file")
    print("2. Import font routes in your FastAPI app:")
    print("   from de_onderbuik_v3.api.routes import fonts_local")
    print("   app.include_router(fonts_local.router)")
    print("3. Update your HTML template to use:")
    print('   <link rel="stylesheet" href="/api/fonts/berkeley-mono.css">')
    print("\n⚠️  Remember: NEVER commit the protected_fonts directory!")
    
    # Optional: Remove original fonts directory
    print("\n" + "=" * 60)
    response = input("Remove original fonts directory? (y/N): ").lower()
    if response == 'y':
        shutil.rmtree("fonts")
        print("✅ Removed original fonts directory")
    else:
        print("ℹ️  Original fonts kept. Remember to add to .gitignore!")
    
    return True


if __name__ == "__main__":
    success = setup_protected_fonts()
    sys.exit(0 if success else 1)
