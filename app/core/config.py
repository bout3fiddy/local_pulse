import os
from typing import Dict, Any
from dotenv import load_dotenv

load_dotenv()

class Config:
    """Configuration class for the Event Poster Pipeline."""
    
    # API Keys
    GOOGLE_API_KEY = os.getenv('GOOGLE_API_KEY')
    REPLICATE_API_TOKEN = os.getenv('REPLICATE_API_TOKEN')
    HUGGINGFACE_API_TOKEN = os.getenv('HUGGINGFACE_API_TOKEN')
    
    # Model Configurations
    YOLO_MODELS = {
        'replicate': {
            'endpoint': 'https://api.replicate.com/v1/predictions',
            'model_id': 'ultralytics/yolov9:6b31e1b9b25d29ebc1cc0d51f5d41131c0d26148e3e03b423d73f664b0e665003',
            'headers': {
                'Authorization': f'Token {REPLICATE_API_TOKEN}',
                'Content-Type': 'application/json'
            }
        },
        'huggingface': {
            'endpoint': 'https://api-inference.huggingface.co/models/ultralytics/yolov9',
            'headers': {
                'Authorization': f'Bearer {HUGGINGFACE_API_TOKEN}',
                'Content-Type': 'application/json'
            }
        }
    }
    
    TROCR_MODELS = {
        'replicate': {
            'endpoint': 'https://api.replicate.com/v1/predictions',
            'model_id': 'microsoft/trocr-base-handwritten:1c93a3e3bdc1a15b433d8340c0f3b0d6f2d0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0',
            'headers': {
                'Authorization': f'Token {REPLICATE_API_TOKEN}',
                'Content-Type': 'application/json'
            }
        },
        'huggingface': {
            'endpoint': 'https://api-inference.huggingface.co/models/microsoft/trocr-base-handwritten',
            'headers': {
                'Authorization': f'Bearer {HUGGINGFACE_API_TOKEN}',
                'Content-Type': 'application/json'
            }
        }
    }
    
    # Pipeline Settings
    DETECTION_CONFIDENCE_THRESHOLD = 0.25
    DETECTION_IOU_THRESHOLD = 0.45
    PERSPECTIVE_CORRECTION_ENABLED = True
    OCR_CONFIDENCE_THRESHOLD = 0.5
    
    # Image Processing Settings
    MAX_IMAGE_SIZE = 4096  # Maximum image dimension
    SUPPORTED_FORMATS = ['.jpg', '.jpeg', '.png', '.bmp', '.tiff']
    
    # API Settings
    MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB
    REQUEST_TIMEOUT = 300  # 5 minutes
    
    # Gemini Settings
    GEMINI_MODEL = 'gemini-2.0-flash-exp'
    GEMINI_MAX_TOKENS = 1000
    GEMINI_TEMPERATURE = 0.1
    
    @classmethod
    def get_yolo_config(cls, provider: str = 'replicate') -> Dict[str, Any]:
        """Get YOLO model configuration for specified provider."""
        return cls.YOLO_MODELS.get(provider, cls.YOLO_MODELS['replicate'])
    
    @classmethod
    def get_trocr_config(cls, provider: str = 'replicate') -> Dict[str, Any]:
        """Get TrOCR model configuration for specified provider."""
        return cls.TROCR_MODELS.get(provider, cls.TROCR_MODELS['replicate'])
    
    @classmethod
    def validate_config(cls) -> bool:
        """Validate that all required configuration is present."""
        required_keys = ['GOOGLE_API_KEY', 'REPLICATE_API_TOKEN']
        missing_keys = [key for key in required_keys if not getattr(cls, key)]
        
        if missing_keys:
            print(f"Warning: Missing required API keys: {missing_keys}")
            return False
        
        return True
    
    @classmethod
    def get_provider_preference(cls) -> str:
        """Get preferred provider based on available API keys."""
        if cls.REPLICATE_API_TOKEN:
            return 'replicate'
        elif cls.HUGGINGFACE_API_TOKEN:
            return 'huggingface'
        else:
            return 'replicate'  # Default fallback