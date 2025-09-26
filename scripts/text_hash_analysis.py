#!/usr/bin/env python3
"""
Text Hash Analysis and Similarity Testing Script

This script analyzes the robustness of text-based hashing for poster duplicate detection.
It tests how similar text hashes remain when the extracted text undergoes various modifications
that commonly occur with OCR variations from different angles, lighting, and image quality.

Critical Components:
- TextHashAnalyzer: Core class for hash generation and comparison
- Text manipulation functions: Simulate OCR variations (word removal, addition, character errors)
- Similarity metrics: Multiple approaches to measure hash similarity
- Comprehensive testing suite: Tests various scenarios and thresholds
- Rich logging and reporting: Detailed analysis of hash behavior

Navigation:
- TextHashAnalyzer: Main analysis class with hash generation and comparison
- simulate_ocr_variations(): Generate realistic OCR text variations
- test_hash_robustness(): Comprehensive robustness testing
- analyze_similarity_thresholds(): Determine optimal similarity thresholds
- generate_analysis_report(): Create detailed analysis reports

Design Choices:
- Multiple hash algorithms for comparison (MD5, normalized text, word-based)
- Realistic OCR error simulation based on common Tesseract issues
- Multiple similarity metrics (Hamming distance, Jaccard, Levenshtein)
- Configurable test scenarios and parameters
- Rich console output with progress tracking and detailed results
"""

import hashlib
import random
import re
import string
import sys
from pathlib import Path
from typing import Dict, List, Tuple, Set, Any
from dataclasses import dataclass
from enum import Enum
import logging
from difflib import SequenceMatcher
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn
from rich.logging import RichHandler

# Add the project root to Python path
sys.path.append(str(Path(__file__).parent.parent))

# Setup rich console and logging
console = Console()
logging.basicConfig(
    level=logging.INFO,
    format="%(message)s",
    handlers=[RichHandler(console=console, rich_tracebacks=True)]
)
logger = logging.getLogger(__name__)


class HashAlgorithm(Enum):
    """Different hash algorithms for comparison."""
    MD5_NORMALIZED = "md5_normalized"      # Current approach: normalized + MD5
    MD5_RAW = "md5_raw"                   # Raw text MD5
    WORD_SET = "word_set"                 # Set of words hash
    CHAR_FREQUENCY = "char_frequency"      # Character frequency hash


@dataclass
class HashComparisonResult:
    """Result of hash comparison analysis."""
    original_text: str
    modified_text: str
    original_hash: str
    modified_hash: str
    algorithm: HashAlgorithm
    similarity_score: float
    hamming_distance: int
    jaccard_similarity: float
    levenshtein_distance: int
    modification_type: str
    words_changed: int
    chars_changed: int


class TextHashAnalyzer:
    """
    Comprehensive text hash analyzer for poster duplicate detection.
    
    Tests the robustness of different hashing approaches when text undergoes
    common OCR variations like word removal, addition, character substitution,
    and typical OCR errors.
    """
    
    def __init__(self):
        """Initialize the text hash analyzer."""
        self.results = []
        self.test_scenarios = []
        
    def create_text_hash(self, text: str, algorithm: HashAlgorithm = HashAlgorithm.MD5_NORMALIZED) -> str:
        """
        Create hash of text using specified algorithm.
        
        Args:
            text: Input text to hash
            algorithm: Hash algorithm to use
            
        Returns:
            Hash string
        """
        if not text:
            return ""
        
        if algorithm == HashAlgorithm.MD5_NORMALIZED:
            # Current approach: normalize and hash
            normalized = ''.join(sorted(text.lower().split()))
            normalized = ''.join(char for char in normalized if char.isalnum())
            return hashlib.md5(normalized.encode()).hexdigest()
            
        elif algorithm == HashAlgorithm.MD5_RAW:
            # Raw text hash
            return hashlib.md5(text.encode()).hexdigest()
            
        elif algorithm == HashAlgorithm.WORD_SET:
            # Hash of unique words
            words = set(word.lower().strip() for word in text.split() if word.strip())
            words_str = ''.join(sorted(words))
            return hashlib.md5(words_str.encode()).hexdigest()
            
        elif algorithm == HashAlgorithm.CHAR_FREQUENCY:
            # Character frequency hash
            freq = {}
            for char in text.lower():
                if char.isalnum():
                    freq[char] = freq.get(char, 0) + 1
            freq_str = ''.join(f"{k}{v}" for k, v in sorted(freq.items()))
            return hashlib.md5(freq_str.encode()).hexdigest()
            
        return ""

    def calculate_similarity_metrics(self, text1: str, text2: str, hash1: str, hash2: str) -> Dict[str, float]:
        """
        Calculate various similarity metrics between texts and hashes.
        
        Args:
            text1: First text
            text2: Second text
            hash1: First hash
            hash2: Second hash
            
        Returns:
            Dictionary of similarity metrics
        """
        metrics = {}
        
        # Hash exact match
        metrics['hash_exact_match'] = 1.0 if hash1 == hash2 else 0.0
        
        # Hamming distance (for hashes of same length)
        if len(hash1) == len(hash2):
            hamming = sum(c1 != c2 for c1, c2 in zip(hash1, hash2))
            metrics['hamming_distance'] = hamming
            metrics['hamming_similarity'] = 1.0 - (hamming / len(hash1))
        else:
            metrics['hamming_distance'] = len(hash1) + len(hash2)
            metrics['hamming_similarity'] = 0.0
        
        # Text-based similarities
        words1 = set(text1.lower().split())
        words2 = set(text2.lower().split())
        
        # Jaccard similarity (word overlap)
        if words1 or words2:
            intersection = len(words1 & words2)
            union = len(words1 | words2)
            metrics['jaccard_similarity'] = intersection / union if union > 0 else 0.0
        else:
            metrics['jaccard_similarity'] = 1.0
        
        # Levenshtein distance approximation
        matcher = SequenceMatcher(None, text1.lower(), text2.lower())
        metrics['sequence_similarity'] = matcher.ratio()
        
        # Word count similarity
        len1, len2 = len(words1), len(words2)
        if len1 > 0 or len2 > 0:
            metrics['word_count_similarity'] = 1.0 - abs(len1 - len2) / max(len1, len2, 1)
        else:
            metrics['word_count_similarity'] = 1.0
            
        return metrics

    def simulate_ocr_variations(self, original_text: str) -> List[Tuple[str, str, int, int]]:
        """
        Generate realistic OCR text variations.
        
        Args:
            original_text: Original extracted text
            
        Returns:
            List of (modified_text, modification_type, words_changed, chars_changed)
        """
        variations = []
        words = original_text.split()
        
        if not words:
            return variations
        
        # 1. Remove random words (common OCR miss)
        for remove_count in [1, 2, 3, len(words) // 4]:
            if remove_count < len(words):
                modified_words = words.copy()
                removed_indices = random.sample(range(len(words)), min(remove_count, len(words)))
                for idx in sorted(removed_indices, reverse=True):
                    modified_words.pop(idx)
                modified_text = ' '.join(modified_words)
                variations.append((modified_text, f"remove_{remove_count}_words", remove_count, 
                                 len(original_text) - len(modified_text)))
        
        # 2. Add random words (OCR hallucination)
        ocr_noise_words = ["", "a", "the", "and", "or", "of", "in", "to", "for", "with", 
                          "I", "O", "l", "1", "0", "S", "s", "c", "e", "r", "n", "m"]
        for add_count in [1, 2, 3]:
            modified_words = words.copy()
            for _ in range(add_count):
                noise_word = random.choice(ocr_noise_words)
                insert_pos = random.randint(0, len(modified_words))
                modified_words.insert(insert_pos, noise_word)
            modified_text = ' '.join(modified_words)
            variations.append((modified_text, f"add_{add_count}_words", add_count,
                             len(modified_text) - len(original_text)))
        
        # 3. Character substitutions (common OCR errors)
        char_substitutions = {
            'o': '0', '0': 'o', 'i': '1', '1': 'i', 'l': '1', '1': 'l',
            's': '5', '5': 's', 'g': '9', '9': 'g', 'b': '6', '6': 'b',
            'rn': 'm', 'm': 'rn', 'cl': 'd', 'd': 'cl'
        }
        
        for error_count in [1, 2, 3]:
            modified_text = original_text
            chars_changed = 0
            for _ in range(error_count):
                for old_char, new_char in char_substitutions.items():
                    if old_char in modified_text:
                        modified_text = modified_text.replace(old_char, new_char, 1)
                        chars_changed += abs(len(new_char) - len(old_char)) + 1
                        break
            if modified_text != original_text:
                variations.append((modified_text, f"char_errors_{error_count}", 0, chars_changed))
        
        # 4. Case changes (OCR case inconsistency)
        variations.append((original_text.upper(), "all_uppercase", 0, 0))
        variations.append((original_text.lower(), "all_lowercase", 0, 0))
        variations.append((original_text.title(), "title_case", 0, 0))
        
        # 5. Extra whitespace and punctuation (OCR spacing issues)
        spaced_text = re.sub(r'\s+', '  ', original_text)  # Double spaces
        variations.append((spaced_text, "extra_spaces", 0, len(spaced_text) - len(original_text)))
        
        # Remove punctuation (OCR often misses punctuation)
        no_punct = re.sub(r'[^\w\s]', '', original_text)
        if no_punct != original_text:
            variations.append((no_punct, "remove_punctuation", 0, len(original_text) - len(no_punct)))
        
        # 6. Word order changes (rare but possible)
        if len(words) > 2:
            shuffled_words = words.copy()
            random.shuffle(shuffled_words)
            shuffled_text = ' '.join(shuffled_words)
            variations.append((shuffled_text, "word_order_change", 0, 0))
        
        return variations

    def test_hash_robustness(self, test_texts: List[str], algorithms: List[HashAlgorithm] = None) -> List[HashComparisonResult]:
        """
        Test hash robustness across different text variations.
        
        Args:
            test_texts: List of original texts to test
            algorithms: Hash algorithms to test (default: all)
            
        Returns:
            List of comparison results
        """
        if algorithms is None:
            algorithms = list(HashAlgorithm)
        
        results = []
        
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TaskProgressColumn(),
            console=console
        ) as progress:
            
            total_tests = len(test_texts) * len(algorithms)
            task = progress.add_task("Testing hash robustness...", total=total_tests)
            
            for text in test_texts:
                for algorithm in algorithms:
                    original_hash = self.create_text_hash(text, algorithm)
                    variations = self.simulate_ocr_variations(text)
                    
                    for modified_text, mod_type, words_changed, chars_changed in variations:
                        modified_hash = self.create_text_hash(modified_text, algorithm)
                        metrics = self.calculate_similarity_metrics(text, modified_text, original_hash, modified_hash)
                        
                        result = HashComparisonResult(
                            original_text=text,
                            modified_text=modified_text,
                            original_hash=original_hash,
                            modified_hash=modified_hash,
                            algorithm=algorithm,
                            similarity_score=metrics.get('hash_exact_match', 0.0),
                            hamming_distance=int(metrics.get('hamming_distance', 0)),
                            jaccard_similarity=metrics.get('jaccard_similarity', 0.0),
                            levenshtein_distance=int((1.0 - metrics.get('sequence_similarity', 0.0)) * 100),
                            modification_type=mod_type,
                            words_changed=words_changed,
                            chars_changed=chars_changed
                        )
                        results.append(result)
                    
                    progress.advance(task)
        
        return results

    def analyze_similarity_thresholds(self, results: List[HashComparisonResult]) -> Dict[str, Any]:
        """
        Analyze optimal similarity thresholds for duplicate detection.
        
        Args:
            results: List of hash comparison results
            
        Returns:
            Analysis report with threshold recommendations
        """
        analysis = {
            'total_tests': len(results),
            'exact_matches': 0,
            'algorithm_performance': {},
            'modification_type_analysis': {},
            'threshold_recommendations': {}
        }
        
        # Group results by algorithm
        by_algorithm = {}
        for result in results:
            algo = result.algorithm.value
            if algo not in by_algorithm:
                by_algorithm[algo] = []
            by_algorithm[algo].append(result)
        
        # Analyze each algorithm
        for algo, algo_results in by_algorithm.items():
            exact_matches = sum(1 for r in algo_results if r.similarity_score == 1.0)
            high_jaccard = sum(1 for r in algo_results if r.jaccard_similarity > 0.8)
            
            # Find optimal thresholds
            jaccard_scores = [r.jaccard_similarity for r in algo_results]
            hamming_distances = [r.hamming_distance for r in algo_results]
            
            analysis['algorithm_performance'][algo] = {
                'total_tests': len(algo_results),
                'exact_hash_matches': exact_matches,
                'exact_match_rate': exact_matches / len(algo_results) if algo_results else 0,
                'high_jaccard_matches': high_jaccard,
                'high_jaccard_rate': high_jaccard / len(algo_results) if algo_results else 0,
                'avg_jaccard_similarity': sum(jaccard_scores) / len(jaccard_scores) if jaccard_scores else 0,
                'avg_hamming_distance': sum(hamming_distances) / len(hamming_distances) if hamming_distances else 0,
                'max_hamming_distance': max(hamming_distances) if hamming_distances else 0
            }
        
        # Analyze by modification type
        by_mod_type = {}
        for result in results:
            mod_type = result.modification_type
            if mod_type not in by_mod_type:
                by_mod_type[mod_type] = []
            by_mod_type[mod_type].append(result)
        
        for mod_type, mod_results in by_mod_type.items():
            exact_matches = sum(1 for r in mod_results if r.similarity_score == 1.0)
            high_jaccard = sum(1 for r in mod_results if r.jaccard_similarity > 0.7)
            
            analysis['modification_type_analysis'][mod_type] = {
                'total_tests': len(mod_results),
                'exact_matches': exact_matches,
                'exact_match_rate': exact_matches / len(mod_results) if mod_results else 0,
                'high_jaccard_matches': high_jaccard,
                'high_jaccard_rate': high_jaccard / len(mod_results) if mod_results else 0,
                'avg_jaccard': sum(r.jaccard_similarity for r in mod_results) / len(mod_results) if mod_results else 0
            }
        
        # Generate threshold recommendations
        all_jaccard = [r.jaccard_similarity for r in results]
        all_hamming = [r.hamming_distance for r in results]
        
        if all_jaccard:
            analysis['threshold_recommendations'] = {
                'conservative_jaccard_threshold': 0.9,  # High precision
                'balanced_jaccard_threshold': 0.7,      # Balance precision/recall
                'aggressive_jaccard_threshold': 0.5,    # High recall
                'median_jaccard_similarity': sorted(all_jaccard)[len(all_jaccard)//2],
                'mean_jaccard_similarity': sum(all_jaccard) / len(all_jaccard),
                'median_hamming_distance': sorted(all_hamming)[len(all_hamming)//2] if all_hamming else 0,
                'mean_hamming_distance': sum(all_hamming) / len(all_hamming) if all_hamming else 0
            }
        
        return analysis

    def generate_analysis_report(self, results: List[HashComparisonResult], analysis: Dict[str, Any]) -> None:
        """
        Generate comprehensive analysis report.
        
        Args:
            results: Hash comparison results
            analysis: Threshold analysis results
        """
        console.print(Panel.fit(
            "📊 [bold cyan]Text Hash Robustness Analysis Report[/bold cyan]",
            style="cyan"
        ))
        
        # Summary statistics
        console.print(f"\n📈 [bold]Summary Statistics[/bold]")
        console.print(f"Total tests conducted: [green]{analysis['total_tests']}[/green]")
        console.print(f"Algorithms tested: [yellow]{len(analysis['algorithm_performance'])}[/yellow]")
        console.print(f"Modification types: [blue]{len(analysis['modification_type_analysis'])}[/blue]")
        
        # Algorithm performance table
        algo_table = Table(title="Algorithm Performance Comparison")
        algo_table.add_column("Algorithm", style="cyan")
        algo_table.add_column("Total Tests", justify="right", style="yellow")
        algo_table.add_column("Exact Hash Matches", justify="right", style="green")
        algo_table.add_column("Exact Match Rate", justify="right", style="green")
        algo_table.add_column("High Jaccard Rate", justify="right", style="blue")
        algo_table.add_column("Avg Jaccard", justify="right", style="magenta")
        algo_table.add_column("Avg Hamming Dist", justify="right", style="red")
        
        for algo, perf in analysis['algorithm_performance'].items():
            algo_table.add_row(
                algo,
                str(perf['total_tests']),
                str(perf['exact_hash_matches']),
                f"{perf['exact_match_rate']:.1%}",
                f"{perf['high_jaccard_rate']:.1%}",
                f"{perf['avg_jaccard_similarity']:.3f}",
                f"{perf['avg_hamming_distance']:.1f}"
            )
        
        console.print(algo_table)
        
        # Modification type analysis
        mod_table = Table(title="Robustness by Modification Type")
        mod_table.add_column("Modification Type", style="cyan")
        mod_table.add_column("Tests", justify="right", style="yellow")
        mod_table.add_column("Exact Matches", justify="right", style="green")
        mod_table.add_column("Match Rate", justify="right", style="green")
        mod_table.add_column("Avg Jaccard", justify="right", style="blue")
        
        for mod_type, analysis_data in analysis['modification_type_analysis'].items():
            mod_table.add_row(
                mod_type,
                str(analysis_data['total_tests']),
                str(analysis_data['exact_matches']),
                f"{analysis_data['exact_match_rate']:.1%}",
                f"{analysis_data['avg_jaccard']:.3f}"
            )
        
        console.print(mod_table)
        
        # Threshold recommendations
        if 'threshold_recommendations' in analysis:
            thresholds = analysis['threshold_recommendations']
            console.print(f"\n🎯 [bold]Threshold Recommendations[/bold]")
            console.print(f"Conservative Jaccard threshold: [green]{thresholds['conservative_jaccard_threshold']:.1f}[/green] (high precision)")
            console.print(f"Balanced Jaccard threshold: [yellow]{thresholds['balanced_jaccard_threshold']:.1f}[/yellow] (balanced)")
            console.print(f"Aggressive Jaccard threshold: [red]{thresholds['aggressive_jaccard_threshold']:.1f}[/red] (high recall)")
            console.print(f"Mean Jaccard similarity: [blue]{thresholds['mean_jaccard_similarity']:.3f}[/blue]")
            console.print(f"Mean Hamming distance: [magenta]{thresholds['mean_hamming_distance']:.1f}[/magenta]")


def main():
    """Main function to run text hash analysis."""
    
    # Sample poster texts (realistic OCR extractions)
    test_texts = [
        # Event poster 1
        "DONDER NACHT iedere donderdag 28 AUG HITS DIFFERENT GOES MENTAL BROOD VRIENDEN 21 AUG HUSE HARD HOUND SYSTEM & FRIENDS Voor meer info Tivolivredenburg.nl/dondernacht",
        
        # Event poster 2  
        "ILLUSTRATIEMARKT IN VOGELFREI NIJVERHEIDSWEG 6 28 SEPTEMBER 11:00 - 17:00 ZUZA LOCH BOOBIE BABES PATZ VAN DER SLOOT NICK LIEFHEBBER GEMMA PAUWELS SUE DOEKSEN BOB MOLLEMA ROBERT JAN LECHNER JANGO JIM",
        
        # Event poster 3
        "LIVE MUSIC TONIGHT 8PM THE UNDERGROUND CLUB FEATURING DJ SHADOW BEATS ELECTRONIC DANCE MUSIC TICKETS 15 EUROS AT THE DOOR",
        
        # Event poster 4
        "FOOD FESTIVAL SATURDAY SUNDAY CENTRAL PARK LOCAL VENDORS CRAFT BEER WINE LIVE ENTERTAINMENT FAMILY FRIENDLY FREE ADMISSION",
        
        # Event poster 5
        "ART EXHIBITION OPENING RECEPTION FRIDAY 7PM GALLERY MODERN CONTEMPORARY WORKS LOCAL ARTISTS WINE CHEESE EVERYONE WELCOME"
    ]
    
    console.print(Panel.fit(
        "🔍 [bold cyan]Starting Text Hash Analysis[/bold cyan]\n"
        "Testing hash robustness for poster duplicate detection",
        style="cyan"
    ))
    
    # Initialize analyzer
    analyzer = TextHashAnalyzer()
    
    # Run robustness tests
    logger.info("🧪 Running hash robustness tests...")
    results = analyzer.test_hash_robustness(test_texts)
    
    # Analyze similarity thresholds
    logger.info("📊 Analyzing similarity thresholds...")
    analysis = analyzer.analyze_similarity_thresholds(results)
    
    # Generate report
    logger.info("📋 Generating analysis report...")
    analyzer.generate_analysis_report(results, analysis)
    
    # Example similarity comparisons
    console.print(f"\n🔍 [bold]Example Hash Comparisons[/bold]")
    
    # Test specific examples
    original = test_texts[0]
    modified = original.replace("DONDER NACHT", "DONDER").replace("iedere donderdag", "every thursday")
    
    for algo in HashAlgorithm:
        hash1 = analyzer.create_text_hash(original, algo)
        hash2 = analyzer.create_text_hash(modified, algo)
        metrics = analyzer.calculate_similarity_metrics(original, modified, hash1, hash2)
        
        console.print(f"\n[cyan]{algo.value}:[/cyan]")
        console.print(f"  Original hash: {hash1}")
        console.print(f"  Modified hash: {hash2}")
        console.print(f"  Exact match: [{'green' if hash1 == hash2 else 'red'}]{hash1 == hash2}[/]")
        console.print(f"  Jaccard similarity: [blue]{metrics['jaccard_similarity']:.3f}[/blue]")
        console.print(f"  Hamming distance: [yellow]{metrics['hamming_distance']}[/yellow]")
    
    console.print(f"\n✅ [bold green]Analysis complete![/bold green]")
    console.print(f"📈 Tested {len(results)} hash variations across {len(test_texts)} original texts")
    
    return results, analysis


if __name__ == "__main__":
    results, analysis = main()
