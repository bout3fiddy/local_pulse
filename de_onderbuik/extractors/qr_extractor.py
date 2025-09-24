#!/usr/bin/env python3
"""
QR Code to Website URL Extractor

A standalone utility for extracting website URLs from QR codes in images.
Supports multiple detection methods with fallback capabilities and comprehensive CLI interface.

Key Features:
- Hybrid detection: OpenCV QRCodeDetector + LLM vision analysis fallback
- Batch processing capabilities
- Rich logging and progress indicators
- URL validation and cleaning
- Multiple output formats (JSON, CSV, plain text)
- Built-in test suite with generated QR codes

Architecture:
- QRExtractor: Core extraction logic with multiple detection methods
- CLI: Comprehensive command-line interface with subcommands
- Validation: URL validation and cleaning utilities
- Logging: Rich console output with progress indicators

Author: Local Pulse Team
"""

import argparse
import asyncio
import base64
import json
import logging
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from urllib.parse import urlparse

import aiohttp
import cv2
import qrcode
from dotenv import load_dotenv
from PIL import Image
from rich.console import Console
from rich.logging import RichHandler
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table

# Load environment variables
load_dotenv()

# Initialize rich console
console = Console()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(message)s",
    datefmt="[%X]",
    handlers=[RichHandler(console=console, rich_tracebacks=True)]
)
logger = logging.getLogger(__name__)


class QRExtractor:
    """
    QR Code extraction utility with multiple detection methods.
    
    Provides hybrid approach:
    1. OpenCV QRCodeDetector (primary)
    2. LLM vision analysis fallback via OpenRouter
    
    Features:
    - URL validation and cleaning
    - Confidence scoring
    - Error handling with detailed logging
    - Support for multiple QR codes per image
    """
    
    def __init__(self, openrouter_api_key: Optional[str] = None):
        """
        Initialize QR extractor.
        
        @param openrouter_api_key: OpenRouter API key for LLM fallback
        """
        self.openrouter_api_key = openrouter_api_key or os.getenv('OPENROUTER_API_KEY')
        self.opencv_detector = cv2.QRCodeDetector()
        logger.debug("QR extractor initialized with OpenCV and LLM fallback capabilities")
    
    def extract_qr_codes(self, image_path: str) -> Dict:
        """
        Extract QR codes from image using multiple detection methods.
        
        @param image_path: Path to image file
        @return: Dictionary with extraction results
        """
        results = {
            'image_path': image_path,
            'timestamp': datetime.now().isoformat(),
            'qr_codes': [],
            'methods_used': [],
            'success': False,
            'error': None
        }
        
        try:
            # Validate image file
            if not os.path.exists(image_path):
                raise FileNotFoundError(f"Image file not found: {image_path}")
            
            # Load image
            image = cv2.imread(image_path)
            if image is None:
                raise ValueError(f"Could not load image: {image_path}")
            
            logger.info(f"🔍 Analyzing image: {Path(image_path).name}")
            
            # Method 1: OpenCV QRCodeDetector
            opencv_results = self._extract_with_opencv(image)
            if opencv_results:
                results['qr_codes'].extend(opencv_results)
                results['methods_used'].append('opencv')
                logger.info(f"✅ OpenCV detected {len(opencv_results)} QR code(s)")
            
            
            # Method 2: LLM vision analysis (fallback)
            if not results['qr_codes'] and self.openrouter_api_key:
                logger.info("🤖 Trying LLM vision analysis...")
                llm_results = asyncio.run(self._extract_with_llm(image_path))
                if llm_results:
                    results['qr_codes'].extend(llm_results)
                    results['methods_used'].append('llm_vision')
                    logger.info(f"✅ LLM detected {len(llm_results)} QR code(s)")
            
            # Filter and validate URLs
            results['qr_codes'] = self._validate_and_clean_urls(results['qr_codes'])
            results['success'] = len(results['qr_codes']) > 0
            
            if results['success']:
                logger.info(f"🎯 Successfully extracted {len(results['qr_codes'])} valid URL(s)")
            else:
                logger.warning("⚠️ No QR codes found in image")
                
        except Exception as e:
            results['error'] = str(e)
            logger.error(f"❌ Error processing image: {e}")
        
        return results
    
    def _extract_with_opencv(self, image: any) -> List[Dict]:
        """Extract QR codes using OpenCV QRCodeDetector."""
        results = []
        
        try:
            # Detect and decode QR codes
            retval, decoded_info, points, straight_qrcode = self.opencv_detector.detectAndDecodeMulti(image)
            
            if retval and decoded_info:
                for i, data in enumerate(decoded_info):
                    if data:  # Skip empty detections
                        results.append({
                            'data': data,
                            'method': 'opencv',
                            'confidence': 0.9,  # OpenCV doesn't provide confidence, assume high
                            'position': points[i].tolist() if points is not None and i < len(points) else None
                        })
        except Exception as e:
            logger.debug(f"OpenCV detection failed: {e}")
        
        return results
    
    
    async def _extract_with_llm(self, image_path: str) -> List[Dict]:
        """Extract QR codes using LLM vision analysis via OpenRouter."""
        results = []
        
        try:
            # Encode image to base64
            with open(image_path, 'rb') as img_file:
                image_data = base64.b64encode(img_file.read()).decode('utf-8')
            
            # Prepare the prompt
            prompt = """
            Analyze this image for QR codes and extract any URLs or text content they contain.
            
            Look carefully for:
            - Square QR code patterns (black and white squares)
            - QR codes in corners or near contact information
            - Partially visible or stylized QR codes
            
            For each QR code found, extract the exact URL or text content.
            
            Respond in JSON format:
            {
                "qr_codes_found": [
                    {"content": "https://example.com", "confidence": 0.8},
                    {"content": "Contact info text", "confidence": 0.9}
                ]
            }
            
            If no QR codes are found, respond with:
            {"qr_codes_found": []}
            """
            
            # Make API call to OpenRouter
            async with aiohttp.ClientSession() as session:
                headers = {
                    'Authorization': f'Bearer {self.openrouter_api_key}',
                    'Content-Type': 'application/json'
                }
                
                payload = {
                    'model': 'google/gemini-2.5-flash-image-preview',
                    'messages': [
                        {
                            'role': 'user',
                            'content': [
                                {'type': 'text', 'text': prompt},
                                {
                                    'type': 'image_url',
                                    'image_url': {
                                        'url': f'data:image/jpeg;base64,{image_data}'
                                    }
                                }
                            ]
                        }
                    ],
                    'max_tokens': 1000,
                    'temperature': 0.1
                }
                
                async with session.post('https://openrouter.ai/api/v1/chat/completions', 
                                      headers=headers, json=payload) as response:
                    if response.status == 200:
                        data = await response.json()
                        content = data['choices'][0]['message']['content']
                        
                        # Parse JSON response
                        try:
                            parsed = json.loads(content)
                            qr_codes = parsed.get('qr_codes_found', [])
                            
                            for qr in qr_codes:
                                results.append({
                                    'data': qr.get('content', ''),
                                    'method': 'llm_vision',
                                    'confidence': qr.get('confidence', 0.7),
                                    'position': None
                                })
                        except json.JSONDecodeError:
                            # Fallback: extract URLs from text response
                            urls = re.findall(r'https?://[^\s\n\r"\']+', content)
                            for url in urls:
                                results.append({
                                    'data': url,
                                    'method': 'llm_vision',
                                    'confidence': 0.6,
                                    'position': None
                                })
                    else:
                        logger.warning(f"LLM API request failed: {response.status}")
        
        except Exception as e:
            logger.debug(f"LLM detection failed: {e}")
        
        return results
    
    def _validate_and_clean_urls(self, qr_codes: List[Dict]) -> List[Dict]:
        """Validate and clean extracted URLs."""
        cleaned_results = []
        
        for qr in qr_codes:
            data = qr['data'].strip()
            
            # Check if it's a URL
            if self._is_valid_url(data):
                qr['is_url'] = True
                qr['url_type'] = self._classify_url(data)
                cleaned_results.append(qr)
            elif data:  # Non-URL content but not empty
                qr['is_url'] = False
                qr['url_type'] = 'text'
                cleaned_results.append(qr)
        
        return cleaned_results
    
    def _is_valid_url(self, text: str) -> bool:
        """Check if text is a valid URL."""
        try:
            result = urlparse(text)
            return all([result.scheme, result.netloc])
        except:
            return False
    
    def _classify_url(self, url: str) -> str:
        """Classify URL type based on domain."""
        domain = urlparse(url).netloc.lower()
        
        if 'instagram.com' in domain:
            return 'instagram'
        elif 'facebook.com' in domain or 'fb.me' in domain:
            return 'facebook'
        elif 'twitter.com' in domain or 't.co' in domain:
            return 'twitter'
        elif 'youtube.com' in domain or 'youtu.be' in domain:
            return 'youtube'
        elif 'spotify.com' in domain:
            return 'spotify'
        elif 'eventbrite.com' in domain:
            return 'eventbrite'
        elif 'ticketmaster.com' in domain:
            return 'ticketmaster'
        else:
            return 'website'


def format_results(results: Dict, output_format: str = 'table') -> str:
    """Format extraction results for display."""
    if output_format == 'json':
        return json.dumps(results, indent=2)
    
    elif output_format == 'csv':
        lines = ['URL,Method,Confidence,Type']
        for qr in results['qr_codes']:
            if qr.get('is_url', False):
                lines.append(f"{qr['data']},{qr['method']},{qr['confidence']},{qr.get('url_type', 'unknown')}")
        return '\n'.join(lines)
    
    elif output_format == 'urls':
        urls = [qr['data'] for qr in results['qr_codes'] if qr.get('is_url', False)]
        return '\n'.join(urls)
    
    else:  # table format
        if not results['qr_codes']:
            return "No QR codes found."
        
        table = Table(title=f"QR Codes from {Path(results['image_path']).name}")
        table.add_column("Content", style="cyan", no_wrap=False)
        table.add_column("Type", style="magenta")
        table.add_column("Method", style="green")
        table.add_column("Confidence", style="yellow")
        
        for qr in results['qr_codes']:
            content = qr['data'][:80] + '...' if len(qr['data']) > 80 else qr['data']
            qr_type = qr.get('url_type', 'text') if qr.get('is_url', False) else 'text'
            
            table.add_row(
                content,
                qr_type,
                qr['method'],
                f"{qr['confidence']:.2f}"
            )
        
        return table


def main():
    """Main CLI interface."""
    parser = argparse.ArgumentParser(
        description='Extract website URLs from QR codes in images',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s extract image.jpg                    # Extract QR codes from single image
  %(prog)s extract image.jpg --format urls      # Output only URLs
  %(prog)s batch images/                        # Process all images in directory
  %(prog)s extract image.jpg --output results.json --format json
        """
    )
    
    subparsers = parser.add_subparsers(dest='command', help='Available commands')
    
    # Extract command
    extract_parser = subparsers.add_parser('extract', help='Extract QR codes from single image')
    extract_parser.add_argument('image', help='Path to image file')
    extract_parser.add_argument('--format', choices=['table', 'json', 'csv', 'urls'], 
                               default='table', help='Output format')
    extract_parser.add_argument('--output', '-o', help='Output file (default: stdout)')
    extract_parser.add_argument('--verbose', '-v', action='store_true', help='Verbose logging')
    
    # Batch command
    batch_parser = subparsers.add_parser('batch', help='Process multiple images')
    batch_parser.add_argument('directory', help='Directory containing images')
    batch_parser.add_argument('--format', choices=['table', 'json', 'csv'], 
                             default='json', help='Output format')
    batch_parser.add_argument('--output', '-o', help='Output file (default: stdout)')
    batch_parser.add_argument('--extensions', default='jpg,jpeg,png,gif,bmp', 
                             help='Image file extensions (comma-separated)')
    batch_parser.add_argument('--verbose', '-v', action='store_true', help='Verbose logging')
    
    # Test command
    test_parser = subparsers.add_parser('test', help='Test QR extraction capabilities')
    test_parser.add_argument('--verbose', '-v', action='store_true', help='Verbose logging')
    
    args = parser.parse_args()
    
    if not args.command:
        parser.print_help()
        return
    
    # Set logging level
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)
    
    # Initialize extractor
    extractor = QRExtractor()
    
    if args.command == 'extract':
        # Extract from single image
        results = extractor.extract_qr_codes(args.image)
        
        # Format output
        if args.format == 'table':
            output = format_results(results, args.format)
            if isinstance(output, Table):
                console.print(output)
            else:
                print(output)
        else:
            output = format_results(results, args.format)
            if args.output:
                with open(args.output, 'w') as f:
                    f.write(output)
                console.print(f"✅ Results saved to {args.output}")
            else:
                print(output)
    
    elif args.command == 'batch':
        # Process directory of images
        directory = Path(args.directory)
        if not directory.exists():
            console.print(f"❌ Directory not found: {args.directory}")
            return
        
        extensions = args.extensions.split(',')
        image_files = []
        for ext in extensions:
            image_files.extend(directory.glob(f'*.{ext.strip()}'))
            image_files.extend(directory.glob(f'*.{ext.strip().upper()}'))
        
        if not image_files:
            console.print(f"❌ No image files found in {args.directory}")
            return
        
        console.print(f"🔍 Processing {len(image_files)} image(s)...")
        
        all_results = []
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=console
        ) as progress:
            task = progress.add_task("Processing images...", total=len(image_files))
            
            for image_file in image_files:
                progress.update(task, description=f"Processing {image_file.name}")
                results = extractor.extract_qr_codes(str(image_file))
                all_results.append(results)
                progress.advance(task)
        
        # Format and output results
        if args.format == 'json':
            output = json.dumps(all_results, indent=2)
        else:
            # Create summary table
            table = Table(title="Batch QR Code Extraction Results")
            table.add_column("Image", style="cyan")
            table.add_column("QR Codes Found", style="green")
            table.add_column("URLs", style="magenta")
            table.add_column("Methods", style="yellow")
            
            for result in all_results:
                image_name = Path(result['image_path']).name
                qr_count = len(result['qr_codes'])
                url_count = sum(1 for qr in result['qr_codes'] if qr.get('is_url', False))
                methods = ', '.join(result['methods_used'])
                
                table.add_row(image_name, str(qr_count), str(url_count), methods)
            
            if args.output:
                # For file output, use JSON format
                with open(args.output, 'w') as f:
                    json.dump(all_results, f, indent=2)
                console.print(f"✅ Results saved to {args.output}")
            
            console.print(table)
            return
        
        if args.output:
            with open(args.output, 'w') as f:
                f.write(output)
            console.print(f"✅ Results saved to {args.output}")
        else:
            print(output)
    
    elif args.command == 'test':
        # Test extraction capabilities
        console.print("🧪 Testing QR extraction capabilities...")
        
        # Check available methods
        methods = ['OpenCV QRCodeDetector']
        if extractor.openrouter_api_key:
            methods.append('LLM Vision (OpenRouter)')
        
        console.print(f"Available methods: {', '.join(methods)}")
        
        # Create test QR code
        qr = qrcode.QRCode(version=1, box_size=10, border=5)
        qr.add_data('https://example.com/test')
        qr.make(fit=True)
        
        img = qr.make_image(fill_color="black", back_color="white")
        test_path = 'test_qr.png'
        img.save(test_path)
        
        # Test extraction
        results = extractor.extract_qr_codes(test_path)
        
        if results['success']:
            console.print("✅ Test QR code extraction successful!")
            console.print(format_results(results, 'table'))
        else:
            console.print("❌ Test QR code extraction failed")
        
        # Clean up
        os.remove(test_path)


if __name__ == '__main__':
    main()
