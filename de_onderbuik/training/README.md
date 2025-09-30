# Poster Classification Training

Binary classifier to distinguish **event posters** (concerts, theater, festivals) from **non-event posters** (advertisements, menus, promotional materials).

## Architecture

- **Feature Extraction**: Reuses existing ResNet50 SSCD embeddings (2048-dim)
- **Classifier**: Support Vector Machine (SVM) with linear or RBF kernel
- **Training Data**: 50-200 labeled images (event/non-event)
- **Training Time**: <2 minutes on CPU (MacBook)
- **Inference Time**: ~0.3s per image (dominated by SSCD extraction)

## Quick Start

### 1. Prepare Training Data

Create two directories with labeled images:

```bash
mkdir -p training_data/event_posters
mkdir -p training_data/non_event_posters
```

**Event Posters** (concerts, theater, performances):

- Copy your existing event poster images
- Download/photograph more event posters
- Minimum: 25 images
- Recommended: 50-100 images

**Non-Event Posters** (advertisements, menus, promos):

- Download from Google Images:
  - "restaurant promotional poster"
  - "cafe menu board"
  - "product sale poster"
  - "store hours poster"
  - "business advertisement poster"
- Minimum: 25 images
- Recommended: 50-100 images

### 2. Train the Classifier

```python
from de_onderbuik.training.train_poster_classifier import train_classifier

result = train_classifier(
    event_poster_dir="training_data/event_posters",
    non_event_poster_dir="training_data/non_event_posters",
    output_path="models/poster_classifier.pkl",
    test_size=0.2,  # 20% held out for testing
    cv_folds=5,     # 5-fold cross-validation
    kernel='linear' # 'linear' or 'rbf'
)

print(f"Test Accuracy: {result.accuracy:.3f}")
print(f"Test F1 Score: {result.f1_score:.3f}")
```

Or run directly:

```bash
poetry run python de_onderbuik/training/train_poster_classifier.py
```

### 3. Use the Classifier

```python
from de_onderbuik.training.poster_classifier import PosterClassifier

# Load trained model
classifier = PosterClassifier.load("models/poster_classifier.pkl")

# Classify single poster
is_event, confidence = classifier.classify("path/to/poster.jpg")
if is_event:
    print(f"✅ Event poster (confidence: {confidence:.3f})")
else:
    print(f"❌ Non-event poster (confidence: {confidence:.3f})")

# Classify multiple posters
results = classifier.classify_batch([
    "poster1.jpg",
    "poster2.jpg",
    "poster3.jpg"
])

# Filter to only event posters
event_posters = classifier.filter_event_posters(
    image_paths=all_posters,
    min_confidence=0.5
)
```

## Training Configuration

### Basic Training (Fast)

```python
result = train_classifier(
    event_poster_dir="training_data/event_posters",
    non_event_poster_dir="training_data/non_event_posters",
    output_path="models/poster_classifier.pkl",
    kernel='linear',              # Linear kernel (fastest)
    tune_hyperparameters=False    # Use default parameters
)
```

**Time**: 30-60 seconds for 100 images

### Advanced Training (Best Performance)

```python
result = train_classifier(
    event_poster_dir="training_data/event_posters",
    non_event_poster_dir="training_data/non_event_posters",
    output_path="models/poster_classifier.pkl",
    kernel='rbf',                 # RBF kernel (more flexible)
    tune_hyperparameters=True,    # Grid search for best params
    cv_folds=10                   # More thorough cross-validation
)
```

**Time**: 1-3 minutes for 100 images

## Performance Metrics

### Understanding the Output

After training, you'll see:

```
📊 TEST SET EVALUATION RESULTS
Overall Accuracy: 0.850

Non-Event Class Performance (Critical for Filtering):
  Precision: 0.833 (% of predicted non-events that are correct)
  Recall:    0.800 (% of actual non-events that are caught)
  F1 Score:  0.816 (harmonic mean of precision and recall)

Confusion Matrix:
                Predicted
              Non-Event  Event
Actual Non-E      8        2
       Event      1        9
```

### What Good Performance Looks Like

- **F1 Score ≥ 0.80**: Excellent, ready for production
- **F1 Score 0.70-0.79**: Good, usable with some errors
- **F1 Score < 0.70**: Needs more training data

### What Each Metric Means

- **Precision**: Of all posters we reject (predict non-event), how many are actually non-events?
  - High precision = few false rejections of event posters
- **Recall**: Of all actual non-event posters, how many do we catch?

  - High recall = we catch most advertisements/menus

- **F1 Score**: Balance between precision and recall
  - Use this as your main metric

## Handling Class Imbalance

If you have many more event posters than non-event (or vice versa):

```python
# The classifier automatically handles this with class_weight='balanced'
# But you can help by collecting more examples of the minority class
```

Your friend was right - real usage will likely have 5-10x more event posters than ads. The SVM handles this automatically by:

- Weighting classes inversely to their frequency
- Using stratified splitting to maintain balance in train/test
- Optimizing F1 score instead of raw accuracy

## Integration with Ingestion Pipeline

Add classification to your poster ingestion:

```python
from de_onderbuik.ingest_poster import PosterIngestionPipeline
from de_onderbuik.training.poster_classifier import PosterClassifier

# Load classifier
classifier = PosterClassifier.load("models/poster_classifier.pkl")

# In your ingestion pipeline
async def ingest_with_classification(image_path: str):
    # Step 1: Classify poster type
    is_event, confidence = classifier.classify(image_path)

    if not is_event:
        logger.info(f"❌ Rejected non-event poster (confidence: {confidence:.3f})")
        return None  # Skip enrichment

    # Step 2: Check for duplicates (existing SSCD pipeline)
    result = await ingestion_pipeline.ingest(image_path)

    return result
```

## Troubleshooting

### Low Recall (<0.70)

**Problem**: Model misses many non-event posters (lets ads through)

**Solution**:

1. Collect 20-30 more non-event examples
2. Focus on types the model misses (check false negatives)
3. Try RBF kernel instead of linear

### Low Precision (<0.70)

**Problem**: Model rejects too many event posters

**Solution**:

1. Collect 20-30 more diverse event poster examples
2. Include edge cases (minimalist posters, unusual designs)
3. Check if your event posters look like ads

### Training Fails with "Insufficient Data"

**Problem**: Not enough images in training directories

**Solution**:

- Need minimum 10 images per class
- Recommended: 25+ per class
- Collect more training data

### Model File Too Large

**Problem**: Saved model is >100MB

**Solution**:

- Use linear kernel (smaller models)
- Reduce training data slightly
- This is rare with SVM - usually 5-50MB

## Cost Analysis

### Training Cost

- **Time**: <2 minutes on MacBook (no lag)
- **Compute**: Pure CPU, no GPU needed
- **Money**: $0 (reuses existing SSCD embeddings)

### Inference Cost

- **Time**: ~0.3s per image (same as current SSCD extraction)
- **Additional Latency**: <1ms (SVM classification)
- **Money**: $0 (no API calls)

### Cost Savings

If 30% of submitted images are non-events (ads, menus):

- **Before**: Enrich all images → $X per 100 images
- **After**: Filter out 30 non-events → $0.7X per 100 images
- **Savings**: 30% reduction in enrichment costs

## Files

- `__init__.py` - Module initialization
- `train_poster_classifier.py` - Training pipeline
- `poster_classifier.py` - Inference wrapper
- `README.md` - This file

## Requirements

Already in your project:

- ✅ `scikit-learn` - SVM training and inference
- ✅ `numpy` - Array operations
- ✅ `joblib` - Model serialization
- ✅ SSCDExtractor - Feature extraction

No additional dependencies needed.

## Next Steps

1. **Collect training data** (30-60 minutes)

   - Copy your event posters from `images/` folder
   - Download 30-50 non-event posters

2. **Train initial model** (2 minutes)

   - Run training script
   - Check F1 score

3. **If F1 < 0.80, iterate** (optional)

   - Collect 20 more examples of problematic class
   - Retrain

4. **Deploy to production** (5 minutes)

   - Add classification step to ingestion pipeline
   - Monitor results

5. **Monitor and improve** (ongoing)
   - Track false positives/negatives
   - Periodically retrain with new examples
