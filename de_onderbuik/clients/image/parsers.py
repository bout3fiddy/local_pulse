"""
Parser strategies for different object detection models.

This module implements the Strategy Pattern to decouple parsing logic
from the ReplicateClient, making it extensible for new models.
"""

import logging
from de_onderbuik.utils.logging_config import get_logger
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

logger = get_logger(__name__)


# Configuration constants
DEFAULT_CONFIDENCE_THRESHOLD = 0.3
DEFAULT_LABEL = "unknown"
FALLBACK_LABEL = "poster"  # For backward compatibility


@dataclass
class BoundingBox:
    """Represents a bounding box with coordinates."""
    x1: float
    y1: float
    x2: float
    y2: float

    def to_list(self) -> List[float]:
        """Convert to list format [x1, y1, x2, y2]."""
        return [self.x1, self.y1, self.x2, self.y2]

    @classmethod
    def from_list(cls, bbox: List[float]) -> 'BoundingBox':
        """Create BoundingBox from list [x1, y1, x2, y2]."""
        if len(bbox) != 4:
            raise ValueError(f"Bounding box must have 4 elements, got {len(bbox)}")
        return cls(x1=bbox[0], y1=bbox[1], x2=bbox[2], y2=bbox[3])


@dataclass
class Detection:
    """Represents a detection result with structured data."""
    bbox: BoundingBox
    confidence: float
    label: str
    model: str
    fallback: bool = False
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary format for backward compatibility."""
        result = {
            'bbox': self.bbox.to_list(),
            'confidence': self.confidence,
            'label': self.label,
            'model': self.model
        }
        if self.fallback:
            result['fallback'] = self.fallback
        if self.error:
            result['error'] = self.error
        return result


@dataclass
class ParserConfig:
    """Configuration for parser behavior."""
    confidence_threshold: float = DEFAULT_CONFIDENCE_THRESHOLD
    default_label: str = DEFAULT_LABEL
    fallback_label: str = FALLBACK_LABEL


class BaseParser(ABC):
    """Abstract base class for detection model output parsers."""

    def __init__(self, config: Optional[ParserConfig] = None) -> None:
        """
        Initialize parser with configuration.

        Args:
            config: Parser configuration, uses defaults if None
        """
        self.config = config or ParserConfig()

    @abstractmethod
    def parse(self, output: Any, model_name: str) -> List[Dict[str, Any]]:
        """
        Parse the raw output from a detection model.

        Args:
            output: Raw output from the detection API
            model_name: Name of the model that generated the output

        Returns:
            List of parsed detection regions as dictionaries
        """
        pass

    def parse_structured(self, output: Any, model_name: str) -> List[Detection]:
        """
        Parse the raw output and return structured Detection objects.

        Args:
            output: Raw output from the detection API
            model_name: Name of the model that generated the output

        Returns:
            List of structured Detection objects
        """
        dict_results = self.parse(output, model_name)
        detections = []

        for result in dict_results:
            try:
                bbox = BoundingBox.from_list(result['bbox'])
                detection = Detection(
                    bbox=bbox,
                    confidence=result['confidence'],
                    label=result['label'],
                    model=result['model'],
                    fallback=result.get('fallback', False),
                    error=result.get('error')
                )
                detections.append(detection)
            except (KeyError, ValueError, TypeError) as e:
                logger.warning(f"Failed to convert result to Detection object: {e}")
                continue

        return detections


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
                label = detection.get('label', self.config.fallback_label)

                # Validate bbox format
                if not isinstance(bbox, list) or len(bbox) != 4:
                    logger.warning(f"Invalid bbox format in detection {i}: {bbox}")
                    continue

                # Validate confidence
                if not isinstance(confidence, (int, float)) or confidence <= 0:
                    logger.warning(f"Invalid confidence in detection {i}: {confidence}")
                    continue

                # Apply confidence threshold
                if confidence > self.config.confidence_threshold:
                    regions.append({
                        'bbox': bbox,
                        'confidence': float(confidence),
                        'label': str(label),
                        'model': model_name
                    })
                else:
                    logger.debug(f"Skipping low-confidence detection: {confidence}")

            logger.info(f"Parsed {len(regions)} valid regions from {len(detections)} detections")

        except (KeyError, TypeError, AttributeError) as e:
            logger.error(f"Data format error parsing {model_name} output: {e}")
        except ValueError as e:
            logger.error(f"Value error parsing {model_name} output: {e}")
        except Exception as e:
            logger.error(f"Unexpected error parsing {model_name} output: {e}")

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
                        class_name = detection.get('class', self.config.default_label)

                        # Convert YOLO format (x, y, w, h) to bbox format (x1, y1, x2, y2)
                        bbox = [x, y, x + w, y + h]

                        if confidence > self.config.confidence_threshold:
                            regions.append({
                                'bbox': bbox,
                                'confidence': float(confidence),
                                'label': str(class_name),
                                'model': model_name
                            })

        except (KeyError, TypeError, AttributeError) as e:
            logger.error(f"Data format error parsing {model_name} output: {e}")
        except ValueError as e:
            logger.error(f"Value error parsing {model_name} output: {e}")
        except Exception as e:
            logger.error(f"Unexpected error parsing {model_name} output: {e}")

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

        Raises:
            ValueError: If model_name is empty or parser is not a BaseParser
            TypeError: If parser is not an instance of BaseParser
        """
        if not model_name or not model_name.strip():
            raise ValueError("Model name cannot be empty")

        if not isinstance(parser, BaseParser):
            raise TypeError(f"Parser must be an instance of BaseParser, got {type(parser)}")

        cls._parsers[model_name.strip()] = parser
        logger.info(f"Registered parser for model: {model_name.strip()}")

    @classmethod
    def get_supported_models(cls) -> List[str]:
        """
        Get list of models with available parsers.

        Returns:
            List of supported model names
        """
        return list(cls._parsers.keys())
