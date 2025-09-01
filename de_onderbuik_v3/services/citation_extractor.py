"""
Citation extraction and validation service.

This module provides:
- Citation extraction from responses
- Source mapping and validation
- Citation formatting
- Reference tracking
"""

import logging
import re
from typing import List, Dict, Optional, Tuple, Any
from dataclasses import dataclass

from de_onderbuik_v3.ai.search.hybrid_search import SearchResult

logger = logging.getLogger(__name__)


@dataclass
class Citation:
    """
    Container for citation information.
    
    Attributes:
        number: Citation number in response [1], [2], etc.
        source_id: ID of the source document
        preview: Preview text of the source
        metadata: Source metadata (venue, date, etc.)
        position: Character position in response
        confidence: Confidence score for the citation
    """
    number: str
    source_id: str
    preview: str
    metadata: Dict[str, Any]
    position: int
    confidence: float = 1.0


class CitationExtractor:
    """
    Extracts and validates citations from responses.
    
    This extractor provides:
    - Pattern-based citation extraction
    - Source mapping and validation
    - Citation enrichment with metadata
    - Quality checks for citations
    """
    
    def __init__(self):
        """Initialize citation extractor."""
        # Citation patterns
        self.citation_pattern = re.compile(r'\[(\d+)\]')
        self.max_preview_length = 200
        
        logger.info("📎 Initialized CitationExtractor")
    
    def extract_citations(self,
                         response: str,
                         search_results: List[SearchResult]) -> List[Citation]:
        """
        Extract and validate citations from response.
        
        Args:
            response: Response text with citations
            search_results: Source documents for mapping
            
        Returns:
            List of validated citations
            
        Note:
            This uses order-based mapping (fragile).
            Future improvement: embed source IDs in context.
        """
        if not response or not search_results:
            return []
        
        logger.debug("📎 Extracting citations from response")
        
        # Find all citation markers with positions
        citation_matches = list(self.citation_pattern.finditer(response))
        
        if not citation_matches:
            logger.debug("No citations found in response")
            return []
        
        # Extract unique citation numbers while preserving order
        seen = set()
        citations = []
        
        for match in citation_matches:
            citation_num = match.group(1)
            position = match.start()
            
            # Skip if already processed
            if citation_num in seen:
                continue
            
            seen.add(citation_num)
            
            # Map to source (1-indexed to 0-indexed)
            source_idx = int(citation_num) - 1
            
            if 0 <= source_idx < len(search_results):
                result = search_results[source_idx]
                
                # Create citation
                citation = Citation(
                    number=citation_num,
                    source_id=result.id,
                    preview=self._create_preview(result.content),
                    metadata=self._extract_key_metadata(result.metadata),
                    position=position,
                    confidence=result.score
                )
                
                citations.append(citation)
            else:
                logger.warning(f"⚠️ Citation [{citation_num}] has no matching source")
        
        logger.info(f"✅ Extracted {len(citations)} valid citations")
        
        return citations
    
    def validate_citations(self,
                          citations: List[Citation],
                          response: str) -> List[Citation]:
        """
        Validate citations for accuracy and relevance.
        
        Args:
            citations: Extracted citations
            response: Response text
            
        Returns:
            Validated citations
        """
        if not citations:
            return []
        
        validated = []
        
        for citation in citations:
            # Check if citation is actually used in response
            if f"[{citation.number}]" not in response:
                logger.warning(f"⚠️ Citation [{citation.number}] not found in response")
                continue
            
            # Check confidence threshold
            if citation.confidence < 0.3:
                logger.warning(f"⚠️ Citation [{citation.number}] has low confidence: {citation.confidence:.2f}")
                continue
            
            validated.append(citation)
        
        logger.debug(f"✅ Validated {len(validated)}/{len(citations)} citations")
        
        return validated
    
    def format_citations(self, citations: List[Citation]) -> str:
        """
        Format citations for display.
        
        Args:
            citations: List of citations
            
        Returns:
            Formatted citation text
        """
        if not citations:
            return ""
        
        formatted_parts = ["📚 Sources:"]
        
        for citation in citations:
            # Format each citation
            parts = [f"[{citation.number}]"]
            
            # Add key metadata
            if citation.metadata:
                if citation.metadata.get("title"):
                    parts.append(citation.metadata["title"])
                if citation.metadata.get("venue"):
                    parts.append(f"@ {citation.metadata['venue']}")
                if citation.metadata.get("date"):
                    parts.append(f"- {citation.metadata['date']}")
            
            # Add preview if no title
            if not citation.metadata.get("title"):
                parts.append(citation.preview)
            
            formatted_parts.append(" ".join(parts))
        
        return "\n".join(formatted_parts)
    
    def enrich_response_with_citations(self,
                                      response: str,
                                      citations: List[Citation]) -> str:
        """
        Enrich response with inline citation tooltips.
        
        Args:
            response: Original response
            citations: Extracted citations
            
        Returns:
            Enriched response with citation details
        """
        if not citations:
            return response
        
        # Create citation map for quick lookup
        citation_map = {c.number: c for c in citations}
        
        # Replace citations with enriched versions
        def replace_citation(match):
            num = match.group(1)
            if num in citation_map:
                citation = citation_map[num]
                # Add tooltip-like information
                title = citation.metadata.get("title", "Source")
                return f"[{num}](📎 {title})"
            return match.group(0)
        
        enriched = self.citation_pattern.sub(replace_citation, response)
        
        # Add sources section at the end
        if citations:
            sources = self.format_citations(citations)
            enriched = f"{enriched}\n\n{sources}"
        
        return enriched
    
    def _create_preview(self, content: str) -> str:
        """
        Create preview text from content.
        
        Args:
            content: Full content text
            
        Returns:
            Preview string
        """
        if not content:
            return ""
        
        # Clean and truncate
        preview = content.strip()
        
        # Remove excessive whitespace
        preview = re.sub(r'\s+', ' ', preview)
        
        # Truncate to max length
        if len(preview) > self.max_preview_length:
            preview = preview[:self.max_preview_length]
            # Try to end at word boundary
            last_space = preview.rfind(' ')
            if last_space > self.max_preview_length * 0.8:
                preview = preview[:last_space]
            preview += "..."
        
        return preview
    
    def _extract_key_metadata(self, metadata: Optional[Dict]) -> Dict[str, Any]:
        """
        Extract key metadata fields for citations.
        
        Args:
            metadata: Full metadata dictionary
            
        Returns:
            Key metadata fields
        """
        if not metadata:
            return {}
        
        # Key fields to preserve
        key_fields = [
            "title", "venue", "date", "time",
            "artist", "genre", "price", "url"
        ]
        
        return {
            k: v for k, v in metadata.items()
            if k in key_fields and v
        }
    
    def get_citation_context(self,
                            response: str,
                            citation_number: str,
                            context_chars: int = 100) -> Tuple[str, str]:
        """
        Get context around a citation in the response.
        
        Args:
            response: Response text
            citation_number: Citation number to find
            context_chars: Characters of context to include
            
        Returns:
            Tuple of (before_context, after_context)
        """
        pattern = f"\\[{citation_number}\\]"
        match = re.search(pattern, response)
        
        if not match:
            return ("", "")
        
        start = max(0, match.start() - context_chars)
        end = min(len(response), match.end() + context_chars)
        
        before = response[start:match.start()].strip()
        after = response[match.end():end].strip()
        
        # Add ellipsis if truncated
        if start > 0:
            before = "..." + before
        if end < len(response):
            after = after + "..."
        
        return (before, after)
    
    def analyze_citation_usage(self, 
                              response: str,
                              citations: List[Citation]) -> Dict[str, Any]:
        """
        Analyze how citations are used in the response.
        
        Args:
            response: Response text
            citations: Extracted citations
            
        Returns:
            Analysis dictionary with statistics
        """
        analysis = {
            "total_citations": len(citations),
            "unique_sources": len(set(c.source_id for c in citations)),
            "citation_density": 0.0,
            "average_confidence": 0.0,
            "distribution": {}
        }
        
        if not citations:
            return analysis
        
        # Calculate citation density (citations per 100 words)
        word_count = len(response.split())
        if word_count > 0:
            analysis["citation_density"] = (len(citations) / word_count) * 100
        
        # Average confidence
        analysis["average_confidence"] = sum(c.confidence for c in citations) / len(citations)
        
        # Distribution across response
        response_length = len(response)
        if response_length > 0:
            for citation in citations:
                position_pct = (citation.position / response_length) * 100
                if position_pct < 33:
                    analysis["distribution"]["beginning"] = analysis["distribution"].get("beginning", 0) + 1
                elif position_pct < 66:
                    analysis["distribution"]["middle"] = analysis["distribution"].get("middle", 0) + 1
                else:
                    analysis["distribution"]["end"] = analysis["distribution"].get("end", 0) + 1
        
        logger.debug(f"📊 Citation analysis: {analysis}")
        
        return analysis
