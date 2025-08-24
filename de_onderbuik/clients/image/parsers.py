"""
Parser strategies for different object detection models.

This module implements the Strategy Pattern to decouple parsing logic
from the ReplicateClient, making it extensible for new models.
"""

import logging
from abc import ABC, abstractmethod
from typing import Any, Dict, List

logger = logging.getLogger(__name__)


class BaseParser(ABC):
    """Abstract base class for detection model output parsers."""
    
    @abstractmethod
    def parse(self, output: Any, model_name: str) -> List[Dict[str, Any]]:
        """
        Parse the raw output from a detection model.
        
        Args:
            output: Raw output from the detection API
            model_name: Name of the model that generated the output
            
        Returns:
            List of parsed detection regions
        """
        pass


class GroundingDinoParser(BaseParser):
    """Parser for Grounding DINO model output."""
    
    def parse(self, output: Any, model_name: str) -> List[Dict[str, Any]]:
        """
        Parse Grounding DINO detection output.
        
        Expected format:
        {
            "detections": [
                {
                    "bbox": [x1, y1, x2, y2],
                    "confidence": float,
                    "label": str
                }
            ]
        }
        
        Args:
            output: Raw output from Grounding DINO
            model_name: Model identifier
            
        Returns:
            List of parsed detection regions
        """
        regions = []
        
        try:
            if not output or not isinstance(output, dict):
                logger.warning(f"Invalid output format from {model_name}: {type(output)}")
                return regions
            
            detections = output.get('detections', [])
            if not isinstance(detections, list):
                logger.warning(f"Expected 'detections' to be a list, got {type(detections)}")
                return regions
            
            for i, detection in enumerate(detections):
                if not isinstance(detection, dict):
                    logger.warning(f"Detection {i} is not a dict: {type(detection)}")
                    continue
                
                bbox = detection.get('bbox', [])
                confidence = detection.get('confidence', 0.0)
                label = detection.get('label', 'poster')
                
                # Validate bbox format
                if not isinstance(bbox, list) or len(bbox) != 4:
                    logger.warning(f"Invalid bbox format in detection {i}: {bbox}")
                    continue
                
                # Validate confidence
                if not isinstance(confidence, (int, float)) or confidence <= 0:
                    logger.warning(f"Invalid confidence in detection {i}: {confidence}")
                    continue
                
                # Apply confidence threshold
                if confidence > 0.3:
                    regions.append({
                        'bbox': bbox,
                        'confidence': float(confidence),
                        'label': str(label),
                        'model': model_name
                    })
                else:
                    logger.debug(f"Skipping low-confidence detection: {confidence}")
            
            logger.info(f"Parsed {len(regions)} valid regions from {len(detections)} detections")
            
        except Exception as e:
            logger.error(f"Error parsing {model_name} output: {e}")
        
        return regions


class YOLOParser(BaseParser):
    """Parser for YOLO model output (example for extensibility)."""
    
    def parse(self, output: Any, model_name: str) -> List[Dict[str, Any]]:
        """
        Parse YOLO detection output.
        
        This is an example implementation for a hypothetical YOLO model.
        Different YOLO variants may have different output formats.
        
        Args:
            output: Raw output from YOLO
            model_name: Model identifier
            
        Returns:
            List of parsed detection regions
        """
        regions = []
        
        try:
            # Example YOLO output format (this would vary by implementation)
            if isinstance(output, list):
                for detection in output:
                    if isinstance(detection, dict):
                        # YOLO might use different key names
                        x, y, w, h = detection.get('box', [0, 0, 0, 0])
                        confidence = detection.get('score', 0.0)
                        class_name = detection.get('class', 'unknown')
                        
                        # Convert YOLO format (x, y, w, h) to bbox format (x1, y1, x2, y2)
                        bbox = [x, y, x + w, y + h]
                        
                        if confidence > 0.3:
                            regions.append({
                                'bbox': bbox,
                                'confidence': float(confidence),
                                'label': str(class_name),
                                'model': model_name
                            })
            
        except Exception as e:
            logger.error(f"Error parsing {model_name} output: {e}")
        
        return regions


class ParserFactory:
    """Factory for creating appropriate parsers for different models."""
    
    _parsers = {
        'grounding-dino': GroundingDinoParser(),
        'yolo': YOLOParser(),
        # Add more parsers as needed
    }
    
    @classmethod
    def get_parser(cls, model_name: str) -> BaseParser:
        """
        Get the appropriate parser for a model.
        
        Args:
            model_name: Name of the detection model
            
        Returns:
            Parser instance for the model
            
        Raises:
            ValueError: If no parser is available for the model
        """
        parser = cls._parsers.get(model_name)
        if parser is None:
            available_models = list(cls._parsers.keys())
            raise ValueError(
                f"No parser available for model '{model_name}'. "
                f"Available models: {available_models}"
            )
        return parser
    
    @classmethod
    def register_parser(cls, model_name: str, parser: BaseParser) -> None:
        """
        Register a new parser for a model.
        
        Args:
            model_name: Name of the detection model
            parser: Parser instance for the model
        """
        cls._parsers[model_name] = parser
        logger.info(f"Registered parser for model: {model_name}")
    
    @classmethod
    def get_supported_models(cls) -> List[str]:
        """
        Get list of models with available parsers.
        
        Returns:
            List of supported model names
        """
        return list(cls._parsers.keys())
