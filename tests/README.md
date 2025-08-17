# Comprehensive Test Suite for Smart Event Poster Pipeline

This directory contains a well-organized comprehensive test suite to verify that your Smart Event Poster Pipeline with unified database architecture is working correctly.

## 📁 Test Organization

```
tests/
├── unit/                    # Unit tests for individual components
│   ├── test_unified_database.py        # 🆕 Unified database operations
│   ├── test_smart_pipeline.py          # 🆕 Smart pipeline components
│   ├── test_preprocessing.py           # Image preprocessing validation
│   ├── test_secrets_management.py      # Configuration and secrets
│   └── test_segmented_*.py             # Legacy segmented validation
├── integration/             # End-to-end integration tests
│   ├── test_smart_pipeline_integration.py  # 🆕 Smart pipeline E2E tests
│   ├── test_all_images.py               # Comprehensive image testing
│   ├── test_all_images_relaxed.py       # Relaxed settings testing
│   ├── test_openrouter_integration.py   # OpenRouter API tests
│   ├── test_replicate_integration.py    # Replicate API tests
│   └── test_end_to_end_pipeline.py      # Legacy pipeline tests
├── utils/                   # Test utilities and tools
│   ├── create_test_image.py             # Generate synthetic test images
│   ├── multimodal_test_manager.py       # Multimodal AI testing workflow
│   └── run_integration_tests.py         # Comprehensive test runner
├── debug/                   # Debugging and analysis scripts
│   ├── debug_system.py                  # Step-by-step pipeline debugging
│   ├── debug_huggingface_api.py         # API response format analysis
│   └── integration_test_results.log     # Test execution logs
├── demo/                    # Demo scripts and examples
├── fixtures/                # Test data and fixtures
└── images/                  # Test images for processing
```

## 🚀 Quick Start

1. **Set up your API credentials** in `.env` file:

   ```bash
   REPLICATE_API_TOKEN=your_replicate_token_here
   OPENROUTER_API_KEY=your_openrouter_key_here
   ```

2. **Create a test image** (if needed):

   ```bash
   python tests/utils/create_test_image.py
   ```

3. **Run all integration tests**:

   ```bash
   python tests/utils/run_integration_tests.py
   ```

4. **Run smart pipeline tests specifically**:

   ```bash
   # Unit tests for smart pipeline and database
   pytest tests/unit/test_unified_database.py -v
   pytest tests/unit/test_smart_pipeline.py -v

   # Integration tests for smart pipeline
   pytest tests/integration/test_smart_pipeline_integration.py -v
   ```

## Individual Test Components

### 1. Replicate API Tests (`test_replicate_integration.py`)

Tests the Replicate YOLOX object detection API integration:

- Direct API calls with real images using daanelson/yolox model
- Response format validation for YOLOX outputs
- Error handling and edge cases
- Different confidence thresholds
- Performance benchmarking

**Run standalone:**

```bash
python tests/run_integration_tests.py --replicate-only
```

### 2. OpenRouter API Tests (`test_openrouter_integration.py`)

Tests the OpenRouter LLM gateway integration:

- Multimodal image analysis using Gemini models
- Structured data extraction from posters
- Different model configurations
- Error scenarios

**Run standalone:**

```bash
python tests/run_integration_tests.py --openrouter-only
```

### 3. End-to-End Pipeline Tests (`test_end_to_end_pipeline.py`)

Tests the complete pipeline workflow:

- Full pipeline execution
- Individual component testing
- Batch processing
- Performance benchmarking

**Run standalone:**

```bash
python tests/run_integration_tests.py --pipeline-only
```

## Debugging Tools

## 🆕 Smart Pipeline Tests

### Smart Pipeline Unit Tests (`unit/test_smart_pipeline.py`)

Comprehensive unit tests for the new smart cost-optimized pipeline:

- Rectangle detection using classical CV
- Database-driven cost optimization
- Similarity-based processing decisions
- Mock AI provider testing
- Performance benchmarking

### Smart Pipeline Integration Tests (`integration/test_smart_pipeline_integration.py`)

End-to-end integration tests with real database operations:

- Complete pipeline processing workflow
- Cost optimization validation
- Database consistency and integrity
- Performance benchmarking
- Error recovery and resilience

### Unified Database Tests (`unit/test_unified_database.py`)

Extensive database operation testing:

- Schema creation and validation
- CRUD operations for all entity types
- Similarity search algorithms
- Analytics and statistics
- Concurrent operations
- Error handling and edge cases

## 🛠️ Debugging Tools

### Debug System (`debug/debug_system.py`)

Step-by-step pipeline debugging:

```bash
python tests/debug/debug_system.py
```

### Debug API Responses (`debug/debug_huggingface_api.py`)

Analyze API response formats:

```bash
python tests/debug/debug_huggingface_api.py
```

### Test Image Creation (`utils/create_test_image.py`)

Create synthetic test images:

```bash
python tests/utils/create_test_image.py --force --width 800 --height 1200
```

### Multimodal Test Manager (`utils/multimodal_test_manager.py`)

Manage multimodal AI testing workflow:

```bash
python tests/utils/multimodal_test_manager.py --all
```

## Understanding Test Results

### ✅ All Tests Pass

Your pipeline is working correctly! You can now:

- Run the full application
- Process your own images
- Deploy to production

### ❌ Tests Fail

**OpenRouter Issues:**

- Check your `OPENROUTER_API_KEY` is valid
- Verify your account has credits
- Check model availability and access
- Review authentication errors

**Replicate Issues:**

- Check your `REPLICATE_API_TOKEN` is valid
- Verify you have API quota remaining
- Check if models are loading (normal for first request)
- Review rate limiting and usage policies

**Legacy Provider Issues (HuggingFace/Portkey):**

- These providers are deprecated but still supported
- Check respective API tokens if using legacy pipeline
- Consider migrating to smart pipeline for better optimization

**Pipeline Issues:**

- Ensure both APIs are working individually first
- Check image processing components
- Review component integration
- Verify all dependencies are installed

## 🧪 Test Coverage

### Smart Pipeline Tests

- [x] Unified database operations (all CRUD operations)
- [x] Classical CV rectangle detection
- [x] SHA256 and perceptual hash similarity matching
- [x] Smart cost optimization logic
- [x] Confidence-based LLM call decisions
- [x] Progressive processing stages
- [x] Database analytics and statistics
- [x] Error handling and system resilience

### API Integration

- [x] OpenRouter multimodal analysis API
- [x] Replicate Grounding DINO object detection API
- [x] Error handling and retries
- [x] Rate limiting handling
- [x] Legacy provider support (HuggingFace/Portkey)

### Pipeline Components

- [x] Smart poster detection with cost optimization
- [x] Classical CV rectangle pre-filtering
- [x] Image processing and hash calculation
- [x] Multimodal analysis with confidence tracking
- [x] Database-driven validation and aggregation
- [x] Similarity detection and result reuse

### Data Flow & Performance

- [x] File input processing with smart caching
- [x] Bytes input processing with optimization
- [x] Batch processing with deduplication
- [x] Database consistency and integrity
- [x] Cost optimization effectiveness
- [x] Performance benchmarking and monitoring
- [x] Concurrent operations and race conditions

## ⚙️ Configuration

### Required Environment Variables

```bash
# Smart Pipeline (Recommended)
OPENROUTER_API_KEY=your_openrouter_key
REPLICATE_API_TOKEN=your_replicate_token

# Legacy Pipeline Support
HUGGINGFACE_API_TOKEN=your_hf_token
PORTKEY_API_KEY=your_portkey_key

# Database & Optimization
UNIFIED_DATABASE_PATH=data/unified_event_database.db
SIMILARITY_PHASH_DISTANCE=5
MIN_LLM_CONFIDENCE_REUSE=0.7
```

### Test Configuration

You can customize test behavior by modifying:

- `tests/conftest.py` - Shared test fixtures
- Individual test files for specific test parameters

## Common Issues and Solutions

### Issue: "Test image not found"

**Solution:** Run `python tests/create_test_image.py` to create a test image.

### Issue: "HUGGINGFACE_API_TOKEN not configured"

**Solution:** Add your Hugging Face token to the `.env` file.

### Issue: "Model is loading" (503 error)

**Solution:** This is normal for first requests. Wait a few moments and retry.

### Issue: "Rate limited" (429 error)

**Solution:** Add delays between requests or check your API quota.

### Issue: "Authentication failed" (401 error)

**Solution:** Verify your API keys are correct and active.

## Advanced Usage

### Custom Test Images

You can use your own test images by placing them in `tests/images/` and updating the test paths.

### Verbose Logging

For detailed debugging information:

```bash
python tests/run_integration_tests.py --verbose
```

### Performance Tuning

Modify test parameters in the test files to match your performance requirements:

- Confidence thresholds
- Image sizes
- Timeout values
- Retry counts

## Support

If you encounter issues:

1. Check the generated `integration_test_results.log` file
2. Run individual test components to isolate issues
3. Use the debugging tools to understand API responses
4. Review the verbose output for detailed error information

The test suite is designed to provide comprehensive debugging information to help you identify and resolve integration issues quickly.
