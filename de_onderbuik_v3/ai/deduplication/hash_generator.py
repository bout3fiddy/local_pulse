"""
Perceptual hash generator for image deduplication

This module implements perceptual hashing for detecting duplicate or
similar images, enabling efficient deduplication of event posters.

Key Features:
- Perceptual hash generation (pHash)
- Hamming distance calculation
- Image preprocessing for consistent hashing
- Configurable similarity thresholds

@author: De Onderbuik v3 Team
@version: 1.0.0
"""

import hashlib
import io
from typing import Optional, Tuple

import numpy as np
import structlog
from PIL import Image


logger = structlog.get_logger(__name__)


class ImageHashGenerator:
    """
    Service for generating perceptual hashes of images.
    
    Uses perceptual hashing algorithms to create fingerprints that
    remain similar even when images are slightly modified.
    """
    
    # Configuration
    HASH_SIZE = 8  # Results in 64-bit hash
    HIGHFREQ_FACTOR = 4  # For DCT
    
    def __init__(self):
        """Initialize the hash generator."""
        self.logger = logger.bind(
            service="image_hash_generator"
        )
    
    async def generate_hash(self, image_bytes: bytes) -> str:
        """
        Generate a perceptual hash for an image.
        
        @param image_bytes: The image bytes to hash
        @type image_bytes: bytes
        @return: Hexadecimal hash string
        @rtype: str
        """
        try:
            # Open image with PIL
            image = Image.open(io.BytesIO(image_bytes))
            
            # Convert to grayscale if needed
            if image.mode != 'L':
                image = image.convert('L')
            
            # Generate pHash
            phash = self._calculate_phash(image)
            
            self.logger.debug(
                "Generated perceptual hash",
                hash_value=phash,
                image_size=image.size
            )
            
            return phash
            
        except Exception as e:
            self.logger.error(
                "Failed to generate perceptual hash",
                error=str(e),
                error_type=type(e).__name__
            )
            # Fall back to SHA256 hash
            return hashlib.sha256(image_bytes).hexdigest()
    
    def _calculate_phash(self, image: Image.Image) -> str:
        """
        Calculate perceptual hash using DCT method.
        
        @param image: PIL Image object (grayscale)
        @type image: Image.Image
        @return: Hex string of the hash
        @rtype: str
        """
        # Resize image to remove high frequencies
        img_size = self.HASH_SIZE * self.HIGHFREQ_FACTOR
        image = image.resize((img_size, img_size), Image.Resampling.LANCZOS)
        
        # Convert to numpy array
        pixels = np.asarray(image)
        
        # Calculate DCT (Discrete Cosine Transform)
        dct = self._dct2d(pixels)
        
        # Get top-left 8x8 (low frequencies)
        dct_low_freq = dct[:self.HASH_SIZE, :self.HASH_SIZE]
        
        # Calculate median (excluding DC component)
        median = np.median(dct_low_freq.flatten()[1:])
        
        # Generate binary hash
        binary_hash = ""
        for i in range(self.HASH_SIZE):
            for j in range(self.HASH_SIZE):
                if i == 0 and j == 0:
                    continue  # Skip DC component
                binary_hash += "1" if dct_low_freq[i, j] > median else "0"
        
        # Convert binary to hex
        hex_hash = hex(int(binary_hash, 2))[2:].rjust(16, '0')
        
        return hex_hash
    
    def _dct2d(self, matrix: np.ndarray) -> np.ndarray:
        """
        Perform 2D Discrete Cosine Transform.
        
        @param matrix: 2D numpy array
        @type matrix: np.ndarray
        @return: DCT coefficients
        @rtype: np.ndarray
        """
        # Simple DCT implementation
        # For production, consider using scipy.fftpack.dct
        rows, cols = matrix.shape
        dct_matrix = np.zeros((rows, cols))
        
        # Apply 1D DCT to each row
        for i in range(rows):
            dct_matrix[i, :] = self._dct1d(matrix[i, :])
        
        # Apply 1D DCT to each column
        for j in range(cols):
            dct_matrix[:, j] = self._dct1d(dct_matrix[:, j])
        
        return dct_matrix
    
    def _dct1d(self, vector: np.ndarray) -> np.ndarray:
        """
        Perform 1D Discrete Cosine Transform.
        
        @param vector: 1D numpy array
        @type vector: np.ndarray
        @return: DCT coefficients
        @rtype: np.ndarray
        """
        N = len(vector)
        result = np.zeros(N)
        
        for k in range(N):
            sum_val = 0
            for n in range(N):
                sum_val += vector[n] * np.cos(np.pi * k * (2 * n + 1) / (2 * N))
            
            if k == 0:
                result[k] = sum_val * np.sqrt(1 / N)
            else:
                result[k] = sum_val * np.sqrt(2 / N)
        
        return result
    
    def calculate_similarity(self, hash1: str, hash2: str) -> float:
        """
        Calculate similarity between two perceptual hashes.
        
        @param hash1: First hash
        @type hash1: str
        @param hash2: Second hash
        @type hash2: str
        @return: Similarity score (0-1, where 1 is identical)
        @rtype: float
        """
        # Convert hex strings to binary
        bin1 = bin(int(hash1, 16))[2:].zfill(64)
        bin2 = bin(int(hash2, 16))[2:].zfill(64)
        
        # Calculate Hamming distance
        hamming_distance = sum(c1 != c2 for c1, c2 in zip(bin1, bin2))
        
        # Convert to similarity score
        similarity = 1 - (hamming_distance / 64)
        
        return similarity
    
    def are_similar(
        self,
        hash1: str,
        hash2: str,
        threshold: float = 0.90
    ) -> bool:
        """
        Check if two hashes are similar enough to be duplicates.
        
        @param hash1: First hash
        @type hash1: str
        @param hash2: Second hash
        @type hash2: str
        @param threshold: Similarity threshold (0-1)
        @type threshold: float
        @return: True if similar enough
        @rtype: bool
        """
        similarity = self.calculate_similarity(hash1, hash2)
        return similarity >= threshold
    
    async def generate_image_fingerprint(
        self,
        image_bytes: bytes
    ) -> dict:
        """
        Generate comprehensive fingerprint for an image.
        
        @param image_bytes: The image bytes
        @type image_bytes: bytes
        @return: Dictionary with various hash types and metadata
        @rtype: dict
        """
        try:
            image = Image.open(io.BytesIO(image_bytes))
            
            # Generate multiple hash types for robustness
            phash = await self.generate_hash(image_bytes)
            sha256 = hashlib.sha256(image_bytes).hexdigest()
            
            # Get image metadata
            width, height = image.size
            format_type = image.format or "unknown"
            mode = image.mode
            
            fingerprint = {
                "phash": phash,
                "sha256": sha256,
                "dimensions": {"width": width, "height": height},
                "format": format_type,
                "mode": mode,
                "size_bytes": len(image_bytes)
            }
            
            self.logger.debug(
                "Generated image fingerprint",
                phash=phash,
                dimensions=f"{width}x{height}",
                format=format_type
            )
            
            return fingerprint
            
        except Exception as e:
            self.logger.error(
                "Failed to generate fingerprint",
                error=str(e)
            )
            # Return minimal fingerprint
            return {
                "phash": None,
                "sha256": hashlib.sha256(image_bytes).hexdigest(),
                "size_bytes": len(image_bytes)
            }
