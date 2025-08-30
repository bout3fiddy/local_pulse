# Prompts Directory

This directory contains versioned prompt templates for the De Onderbuik v2 system. Prompts are organized by workflow and use case, with support for hot-reloading and A/B testing.

## Structure

```
prompts/
├── README.md                    # This file
├── multimodal_analysis.yaml    # Image analysis and entity extraction
├── entity_extraction.yaml      # Enhanced entity recognition
├── enrichment_synthesis.yaml   # Search result synthesis
├── query_parsing.yaml          # Natural language query parsing
├── response_formatting.yaml    # Conversational response generation
└── templates/                  # Reusable prompt components
    ├── system_base.yaml
    └── response_schemas.yaml
```

## Prompt Versioning

Each prompt file includes:

- `version`: Semantic version (e.g., "1.2.0")
- `variables`: Dynamic variables for customization
- `system`: System prompt template
- `user`: User prompt template
- `examples`: Few-shot examples
- `response_schema`: Expected output structure

## Usage in Workflows

Prompts are referenced in workflows using the pattern:

```yaml
content: "${prompts.prompt_name.system}"
```

Variables can be injected:

```yaml
content: "${prompts.prompt_name.system | render(language='nl', focus_entities=['artist', 'venue'])}"
```

## Hot Reloading

Prompts support hot-reloading in development mode. Changes to prompt files are automatically detected and applied without restarting the system.

## Best Practices

1. **Version Control**: Always increment version numbers when making changes
2. **Documentation**: Include clear descriptions of prompt purpose and expected outputs
3. **Testing**: Test prompts with various input types and edge cases
4. **Consistency**: Use consistent variable naming across prompts
5. **Localization**: Support multiple languages where applicable
