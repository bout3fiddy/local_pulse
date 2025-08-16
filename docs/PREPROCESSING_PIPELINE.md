# Image Pre-processing & Validation Pipeline

## 🎯 Overview

The **Image Pre-processing & Validation Pipeline** is a CPU-based, multi-stage validation system that efficiently filters out low-quality or irrelevant images before they reach expensive GPU-based AI models. This system follows fail-fast principles and provides comprehensive logging for all validation steps.

## 🏗️ Architecture

### **Core Principles**

- ✅ **Modular Design**: All logic encapsulated in `ImageValidator` class
- ✅ **Single Entry Point**: One `validate_image()` method executes all checks
- ✅ **Fail-Fast Logic**: Stops immediately when any check fails
- ✅ **Configuration Driven**: All thresholds defined in configuration dictionary
- ✅ **Comprehensive Logging**: Clear log messages for every check and outcome

### **Pipeline Flow**

```mermaid
graph TD
    A[Input Image] --> B[Step 0: Setup & Normalization]
    B --> C[Step 1: Duplicate Check]
    C --> D[Step 2: EXIF Analysis]
    D --> E[Step 3: Aspect Ratio Check]
    E --> F[Step 4: Blur Detection]
    F --> G[Step 5: Contrast Check]
    G --> H[Step 6: Content Heuristics]
    H --> I[✅ Valid Image]

    C -.-> X[❌ Duplicate Found]
    D -.-> X
    E -.-> X
    F -.-> X
    G -.-> X
    H -.-> X
```

## 🔧 Implementation Details

### **Step 0: Initial Setup & Normalization**

**Goal**: Prepare image for reliable analysis by standardizing properties

**Process**:

1. Load image with Pillow for EXIF extraction
2. Convert to OpenCV format (numpy array)
3. Resize if longest side > `MAX_DIMENSION` (default: 1920px)
4. Create grayscale version for subsequent checks

**Tools**: Pillow (PIL), OpenCV

```python
# Configuration
"MAX_DIMENSION": 1920  # Maximum dimension before resizing
```

### **Step 1: Duplicate Check**

**Goal**: Reject images processed before (cheapest and most important filter)

**Process**:

1. **SHA-256 Check**: Calculate hash of raw file, query database
2. **Perceptual Hash Check**: Calculate pHash of normalized image, find similar hashes

**Tools**: `hashlib`, `imagehash`

**Success/Fail Criteria**:

- ❌ **Fail**: Identical SHA-256 found OR pHash within Hamming distance < `PHASH_TOLERANCE`
- ✅ **Success**: No matches found

```python
# Configuration
"PHASH_TOLERANCE": 5  # Hamming distance threshold for perceptual hash
```

### **Step 2: EXIF Data Analysis**

**Goal**: Reject images processed by editing software

**Process**:

1. Extract EXIF Software tag (ID 305)
2. Compare against deny-list (case-insensitive)

**Tools**: Pillow (PIL)

**Success/Fail Criteria**:

- ❌ **Fail**: Software tag contains any deny-listed software
- ✅ **Success**: No software tag or not in deny-list

```python
# Configuration
"EDITING_SOFTWARE_DENYLIST": [
    'Adobe Photoshop', 'Instagram', 'Canva', 'GIMP', 'Lightroom',
    'Snapseed', 'VSCO', 'Facetune', 'PicsArt', 'PhotoDirector'
]
```

### **Step 3: Aspect Ratio Check**

**Goal**: Reject images with extreme, non-poster-like dimensions

**Process**:

1. Calculate aspect ratio: `width / height`
2. Check if within valid range

**Tools**: OpenCV

**Success/Fail Criteria**:

- ❌ **Fail**: Ratio < `MIN_ASPECT_RATIO` OR > `MAX_ASPECT_RATIO`
- ✅ **Success**: Ratio within valid range

```python
# Configuration
"MIN_ASPECT_RATIO": 0.4   # Minimum width/height ratio
"MAX_ASPECT_RATIO": 2.5   # Maximum width/height ratio
```

### **Step 4: Blur Detection**

**Goal**: Reject images too blurry for accurate AI analysis

**Process**:

1. Calculate Laplacian variance on grayscale image
2. Compare against blur threshold

**Tools**: OpenCV

**Success/Fail Criteria**:

- ❌ **Fail**: Variance < `BLUR_THRESHOLD`
- ✅ **Success**: Variance ≥ threshold

```python
# Configuration
"BLUR_THRESHOLD": 100.0  # Minimum Laplacian variance
```

### **Step 5: Contrast Check**

**Goal**: Reject washed-out or too dark images

**Process**:

1. Calculate contrast: `max_intensity - min_intensity`
2. Compare against threshold

**Tools**: OpenCV

**Success/Fail Criteria**:

- ❌ **Fail**: Contrast < `CONTRAST_THRESHOLD`
- ✅ **Success**: Contrast ≥ threshold

```python
# Configuration
"CONTRAST_THRESHOLD": 50  # Minimum pixel intensity range
```

### **Step 6: Content Heuristics**

**Goal**: Detect poster-like content (text) before expensive YOLO processing

**Process**:

1. Apply adaptive threshold to create binary image
2. Find contours in thresholded image
3. Count contours as proxy for text complexity

**Tools**: OpenCV

**Success/Fail Criteria**:

- ❌ **Fail**: Contour count < `MIN_CONTOUR_COUNT`
- ✅ **Success**: Sufficient contours indicating text-like features

```python
# Configuration
"MIN_CONTOUR_COUNT": 50  # Minimum contours for text-like content
```

## 💾 **Hash Database System**

### **SQLite Implementation** (`HashDatabase`)

```python
# Stores SHA-256 and perceptual hashes with metadata
hash_db = HashDatabase("data/image_hashes.db")
hash_db.store_hashes(sha256_hash, perceptual_hash, file_path, file_size)
```

### **In-Memory Implementation** (`InMemoryHashDatabase`)

```python
# For testing or temporary storage
hash_db = InMemoryHashDatabase()
```

### **Database Schema**

```sql
CREATE TABLE image_hashes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sha256_hash TEXT UNIQUE NOT NULL,
    perceptual_hash TEXT NOT NULL,
    file_path TEXT,
    file_size INTEGER,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

## 🚀 **Usage Examples**

### **Basic Usage**

```python
from src.validators import ImageValidator, HashDatabase

# Initialize with default configuration
hash_db = HashDatabase()
validator = ImageValidator(hash_database=hash_db)

# Validate an image
result = validator.validate_image("test_image.jpg")

if result["is_valid"]:
    print("✅ Image passed all validation checks")
    print(f"Metrics: {result['metrics']}")
else:
    print(f"❌ Image failed at step: {result['step_failed']}")
    print(f"Reason: {result['reason']}")
```

### **Custom Configuration**

```python
custom_config = {
    "BLUR_THRESHOLD": 150.0,        # Stricter blur detection
    "CONTRAST_THRESHOLD": 75,       # Higher contrast requirement
    "MIN_CONTOUR_COUNT": 100,       # More text features required
    "PHASH_TOLERANCE": 3,           # Stricter duplicate detection
    "MAX_DIMENSION": 1024           # Smaller max dimension
}

validator = ImageValidator(config=custom_config, hash_database=hash_db)
```

### **Integration with Main Pipeline**

```python
from pipeline import EventPosterPipeline

# Enable pre-processing (default)
pipeline = EventPosterPipeline(
    enable_preprocessing=True,
    image_validator_config={
        "BLUR_THRESHOLD": 120.0,
        "LOG_DETAILED_METRICS": True
    }
)

result = await pipeline.process_image("poster.jpg")

# Check if image passed pre-processing
if "validation_step_failed" in result:
    print(f"Pre-processing failed: {result['error']}")
else:
    print(f"Processing successful: {len(result['events'])} events found")
```

### **Disable Pre-processing**

```python
# For testing or when pre-processing not needed
pipeline = EventPosterPipeline(enable_preprocessing=False)
```

## 📊 **Validation Statistics**

### **Get Statistics**

```python
# From validator directly
stats = validator.get_validation_stats()
print(f"Success rate: {stats['success_rate']:.2%}")
print(f"Failure reasons: {stats['failure_reasons']}")

# From pipeline
pipeline_stats = pipeline.get_validation_stats()
```

### **Example Statistics Output**

```json
{
  "total_processed": 100,
  "passed": 75,
  "failed": 25,
  "success_rate": 0.75,
  "failure_rate": 0.25,
  "failure_reasons": {
    "Image too blurry": 10,
    "Invalid aspect ratio": 8,
    "Insufficient contrast": 4,
    "Image is a duplicate": 3
  }
}
```

## 📈 **Performance Benefits**

### **Cost Savings**

- **Before**: All images sent to expensive GPU models
- **After**: Only validated images reach GPU processing
- **Estimated Savings**: 40-60% reduction in AI API costs

### **Processing Speed**

- **CPU-based filtering**: ~50-100ms per image
- **GPU model calls**: ~2-5 seconds per image
- **Early rejection**: Massive time savings for invalid images

### **Quality Improvement**

- **Duplicate prevention**: Avoid processing same image multiple times
- **Quality assurance**: Only sharp, well-contrasted images processed
- **Content relevance**: Higher likelihood of finding poster-like content

## ⚙️ **Configuration Reference**

### **Default Configuration**

```python
DEFAULT_CONFIG = {
    # Step 0: Normalization
    "MAX_DIMENSION": 1920,

    # Step 1: Duplicate detection
    "PHASH_TOLERANCE": 5,

    # Step 2: EXIF analysis
    "EDITING_SOFTWARE_DENYLIST": [
        'Adobe Photoshop', 'Instagram', 'Canva', 'GIMP', 'Lightroom',
        'Snapseed', 'VSCO', 'Facetune', 'PicsArt', 'PhotoDirector'
    ],

    # Step 3: Aspect ratio
    "MIN_ASPECT_RATIO": 0.4,
    "MAX_ASPECT_RATIO": 2.5,

    # Step 4: Blur detection
    "BLUR_THRESHOLD": 100.0,

    # Step 5: Contrast check
    "CONTRAST_THRESHOLD": 50,

    # Step 6: Content heuristics
    "MIN_CONTOUR_COUNT": 50,

    # Additional settings
    "ENABLE_DUPLICATE_CHECK": True,
    "LOG_DETAILED_METRICS": True
}
```

### **Tuning Guidelines**

#### **For Strict Quality Control**

```python
strict_config = {
    "BLUR_THRESHOLD": 150.0,      # Higher sharpness requirement
    "CONTRAST_THRESHOLD": 75,     # Better contrast needed
    "MIN_CONTOUR_COUNT": 100,     # More text features required
    "PHASH_TOLERANCE": 3          # Stricter duplicate detection
}
```

#### **For Lenient Processing**

```python
lenient_config = {
    "BLUR_THRESHOLD": 50.0,       # Allow slightly blurry images
    "CONTRAST_THRESHOLD": 25,     # Lower contrast acceptable
    "MIN_CONTOUR_COUNT": 25,      # Fewer features needed
    "PHASH_TOLERANCE": 10         # More tolerant duplicate detection
}
```

## 🔍 **Logging and Debugging**

### **Log Levels**

- **INFO**: Normal operation, validation results
- **WARNING**: Failed validations, fallbacks
- **DEBUG**: Detailed metrics (when `LOG_DETAILED_METRICS=True`)
- **ERROR**: System errors, exceptions

### **Example Log Output**

```
INFO: Starting validation for image: poster_001.jpg
INFO: Step 0: Performing initial setup and normalization...
INFO: Setup completed - Original: 2048x1536, Processed: 1920x1440, EXIF tags: 12
INFO: Step 1: Checking for duplicates...
INFO: ✅ Duplicate check PASSED: No duplicates found
INFO: Step 2: Analyzing EXIF data...
INFO: ✅ EXIF check PASSED: No software tag found
INFO: Step 3: Checking aspect ratio...
INFO: ✅ Aspect ratio check PASSED: 1.333 within valid range
INFO: Step 4: Detecting blur...
INFO: ✅ Blur check PASSED: Variance 152.4 above threshold 100.0
INFO: Step 5: Checking contrast...
INFO: ✅ Contrast check PASSED: 198 above threshold 50
INFO: Step 6: Analyzing content heuristics...
INFO: ✅ Content check PASSED: 127 contours above threshold 50
INFO: ✅ Image validation PASSED: poster_001.jpg
```

## 🛠️ **Maintenance**

### **Database Cleanup**

```python
# Clean up old hash entries
removed = hash_db.cleanup_old_entries(days_old=30)
print(f"Removed {removed} old hash entries")

# Get database statistics
stats = hash_db.get_stats()
print(f"Database contains {stats['total_hashes']} hash entries")
```

### **Configuration Updates**

```python
# Update configuration at runtime
validator.update_config({
    "BLUR_THRESHOLD": 120.0,
    "MIN_CONTOUR_COUNT": 75
})

# Reset statistics
validator.reset_stats()
```

## 📋 **Integration Checklist**

- ✅ **Dependencies**: `opencv-python`, `Pillow`, `imagehash` installed
- ✅ **Database**: SQLite database initialized (or in-memory fallback)
- ✅ **Configuration**: Thresholds tuned for your use case
- ✅ **Logging**: Appropriate log level configured
- ✅ **Error Handling**: Graceful fallbacks implemented
- ✅ **Monitoring**: Validation statistics tracked
- ✅ **Testing**: Validation with sample images completed

The Image Pre-processing & Validation Pipeline is now **production-ready** and integrated into the main hybrid pipeline, providing efficient CPU-based filtering to optimize AI processing costs and improve overall system performance!
