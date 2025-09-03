"""
Document ingestion pipeline for poster and chat processing.

Purpose:
    Handle ingestion of documents, posters, and chat data for semantic
    processing and storage in vector databases.

Exports:
    - SemanticIngestionPipeline: Main ingestion pipeline for semantic data
"""

from .semantic_ingestion import SemanticIngestionPipeline

__all__ = ['SemanticIngestionPipeline']
