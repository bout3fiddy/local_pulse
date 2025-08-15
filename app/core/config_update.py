# Configuration update for dual providers
# This shows the clean structure we want to implement

def _init_model_configs(self) -> None:
    """
    Initialize AI provider configurations for optimal performance and cost.
    
    Uses the best tool for each job:
    - Hugging Face: Object detection (YOLO models - faster, cheaper, more accurate)
    - Portkey: Multimodal analysis (LLM flexibility with fallback support)
    """
    # Get API keys
    portkey_api_key = self._secrets.get('PORTKEY_API_KEY')
    portkey_config_id = self._secrets.get('PORTKEY_CONFIG_ID')
    portkey_base_url = self._secrets.get('PORTKEY_BASE_URL')
    huggingface_api_key = self._secrets.get('HUGGINGFACE_API_TOKEN')
    
    # Clean AI Provider Configuration (Dual Provider Architecture)
    self.AI_PROVIDER_CONFIG = {
        'object_detection': {
            'factory_type': 'huggingface',
            'api_key': huggingface_api_key,
            'model': 'hustvl/yolos-tiny',  # Fast, accurate YOLO model
            'provider': 'huggingface',
            'confidence_threshold': 0.7,
            'max_detections': 10,
            'cost_estimate_per_inference': 0.0001,  # ~100x cheaper than GPT-4V
            'fallback': {
                'model': 'facebook/detr-resnet-50',  # Alternative object detection
                'cost_estimate_per_inference': 0.0002
            }
        },
        'multimodal_analysis': {
            'factory_type': 'portkey',
            'api_key': portkey_api_key,
            'config_id': portkey_config_id,
            'base_url': portkey_base_url,
            'model': 'gemini-2.5-flash',  # Primary model
            'provider': 'google',
            'temperature': 0.1,
            'max_tokens': 4000,
            'cost_estimate_per_1k_tokens': 0.001,  # Much cheaper than GPT-4V
            'fallback': {
                'model': 'gpt-4o-mini',  # 60% cheaper than GPT-3.5
                'provider': 'openai',
                'cost_estimate_per_1k_tokens': 0.0015
            }
        }
    }
