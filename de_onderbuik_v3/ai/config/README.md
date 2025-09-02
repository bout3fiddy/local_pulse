# AI Model Configuration

This directory contains all AI-specific configuration managed by AI engineers.

## Model Classification System

We use a capability-based model classification system to ensure appropriate model selection for each task:

### Model Capabilities

| Capability    | Use Cases                                            | Current Model                  | Cost Level |
| ------------- | ---------------------------------------------------- | ------------------------------ | ---------- |
| **THINKING**  | Complex reasoning, analysis, synthesis, conversation | Gemini 2.5 Pro                 | High       |
| **IMAGE**     | Multimodal image understanding, poster analysis      | Gemini 2.5 Flash Image Preview | Medium     |
| **SIMPLE**    | Classification, validation, basic extraction         | Gemini 2.5 Flash               | Low        |
| **EMBEDDING** | Vector generation, similarity search                 | OpenAI text-embedding-3-small  | Low        |

### Task-to-Capability Mapping

| Task Type         | Capability | Rationale                           |
| ----------------- | ---------- | ----------------------------------- |
| `thinking`        | THINKING   | Complex reasoning required          |
| `conversation`    | THINKING   | Natural dialogue needs reasoning    |
| `synthesis`       | THINKING   | Combining information intelligently |
| `analysis`        | THINKING   | Deep understanding required         |
| `extraction`      | SIMPLE     | Basic field extraction              |
| `classification`  | SIMPLE     | Simple categorization               |
| `validation`      | SIMPLE     | Basic quality checks                |
| `multimodal`      | IMAGE      | Image understanding                 |
| `poster_analysis` | IMAGE      | Poster content extraction           |
| `embeddings`      | EMBEDDING  | Vector generation                   |
| `similarity`      | EMBEDDING  | Similarity calculations             |

## Usage Examples

```python
from de_onderbuik_v3.ai.config.models import get_model_config_for_task

# For complex reasoning (uses THINKING capability)
thinking_config = get_model_config_for_task("conversation")
# Returns: {"model": "google/gemini-2.5-pro", "temperature": 0.7, "max_tokens": 2000}

# For simple classification (uses SIMPLE capability)
simple_config = get_model_config_for_task("classification")
# Returns: {"model": "google/gemini-2.5-flash", "temperature": 0.1, "max_tokens": 500}

# For image processing (uses IMAGE capability)
image_config = get_model_config_for_task("poster_analysis")
# Returns: {"model": "google/gemini-2.5-flash-image-preview", "temperature": 0.3, "max_tokens": 1000}
```

## Benefits

1. **Cost Optimization**: Avoid using expensive thinking models for simple tasks
2. **Performance**: Right-sized models for each use case
3. **Maintainability**: Central model configuration
4. **Flexibility**: Easy to swap models by capability
5. **Clarity**: Clear understanding of model usage throughout codebase

## AI Engineer Responsibilities

- Update model selections in `models.py`
- Adjust capability mappings for new tasks
- Monitor model performance and costs
- Tune temperature and token limits per capability
- Add new models as they become available

## Model Selection Principles

- **THINKING**: Use for tasks requiring reasoning, creativity, or complex understanding
- **IMAGE**: Use for any visual content processing
- **SIMPLE**: Use for classification, extraction, validation - anything that can be done with basic pattern matching
- **EMBEDDING**: Use for vector operations and similarity

Never use THINKING models for SIMPLE tasks - this wastes money and resources.
