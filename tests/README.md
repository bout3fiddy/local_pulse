# Integration Tests for Event Poster Pipeline

This directory contains comprehensive integration tests to verify that your Event Poster Pipeline is working correctly with real APIs.

## Quick Start

1. **Set up your API credentials** in `.env` file:

   ```bash
   REPLICATE_API_KEY=your_replicate_token_here
   OPENROUTER_API_KEY=your_openrouter_key_here
   ```

2. **Create a test image** (if needed):

   ```bash
   python tests/create_test_image.py
   ```

3. **Run all integration tests**:
   ```bash
   python tests/run_integration_tests.py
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

### Debug Hugging Face API

If you're having issues with the Hugging Face API:

```bash
python tests/debug_huggingface_api.py
```

This script will:

- Make direct API calls to understand response format
- Test different models
- Show expected vs actual response structures
- Provide debugging recommendations

### Test Image Creation

Create a synthetic test image for testing:

```bash
python tests/create_test_image.py --force --width 800 --height 1200
```

## Understanding Test Results

### ✅ All Tests Pass

Your pipeline is working correctly! You can now:

- Run the full application
- Process your own images
- Deploy to production

### ❌ Tests Fail

**Hugging Face Issues:**

- Check your `HUGGINGFACE_API_TOKEN` is valid
- Verify you have API quota remaining
- Check if models are loading (503 status is normal initially)
- Review rate limiting (429 status)

**Portkey Issues:**

- Check your `PORTKEY_API_KEY` is valid
- Verify your account has credits
- Check routing configuration if using `PORTKEY_CONFIG_ID`
- Review authentication errors

**Pipeline Issues:**

- Ensure both APIs are working individually first
- Check image processing components
- Review component integration
- Verify all dependencies are installed

## Test Coverage

### API Integration

- [x] Hugging Face object detection API
- [x] Portkey multimodal analysis API
- [x] Error handling and retries
- [x] Rate limiting handling

### Pipeline Components

- [x] Poster detection with YOLO models
- [x] Image processing and perspective correction
- [x] Multimodal analysis with LLMs
- [x] Validation and aggregation
- [x] Pre-processing validation
- [x] Segmented poster validation

### Data Flow

- [x] File input processing
- [x] Bytes input processing
- [x] Batch processing
- [x] Error propagation
- [x] Response formatting

### Performance

- [x] Processing time benchmarks
- [x] API call timing
- [x] Memory usage validation
- [x] Concurrent processing

## Configuration

### Required Environment Variables

```bash
# Required
HUGGINGFACE_API_TOKEN=your_token
PORTKEY_API_KEY=your_key

# Optional
PORTKEY_CONFIG_ID=your_config
PORTKEY_BASE_URL=custom_endpoint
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
