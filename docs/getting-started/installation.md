# Installation Guide

This guide provides detailed installation instructions for Local Pulse across different platforms and use cases.

## Installation Methods

### Method 1: Poetry (Recommended for Development)

Poetry provides the most reliable dependency management and is recommended for development and local use.

#### Prerequisites

**Install Poetry:**

```bash
# macOS/Linux
curl -sSL https://install.python-poetry.org | python3 -

# Windows (PowerShell)
(Invoke-WebRequest -Uri https://install.python-poetry.org -UseBasicParsing).Content | py -

# Alternative: using pip
pip install poetry
```

**Install Python 3.9+:**

```bash
# macOS (using Homebrew)
brew install python@3.11

# Ubuntu/Debian
sudo apt update && sudo apt install python3.11 python3.11-venv

# Windows
# Download from python.org or use Microsoft Store
```

#### Installation Steps

```bash
# Clone the repository
git clone https://github.com/your-org/local-pulse.git
cd local-pulse

# Install dependencies
poetry install

# Activate virtual environment
poetry shell

# Verify installation
python -c "import local_pulse; print('✅ Installation successful!')"
```

### Method 2: pip (Simple Installation)

For users who prefer pip or are integrating into existing projects.

```bash
# Install from source
git clone https://github.com/your-org/local-pulse.git
cd local-pulse
pip install -e .

# Or install specific dependencies
pip install -r requirements.txt
```

### Method 3: Docker (Containerized)

Perfect for production deployments or isolated environments.

```bash
# Build the Docker image
git clone https://github.com/your-org/local-pulse.git
cd local-pulse
docker build -t local-pulse:latest .

# Run container
docker run -p 8000:8000 \
  -e OPENROUTER_API_KEY=your-key \
  -e REPLICATE_API_KEY=your-key \
  local-pulse:latest
```

### Method 4: Pre-built Package (Coming Soon)

```bash
# PyPI installation (planned)
pip install local-pulse

# Conda installation (planned)
conda install -c conda-forge local-pulse
```

## Platform-Specific Instructions

### macOS

```bash
# Install system dependencies
brew install python@3.11 poetry

# Clone and install
git clone https://github.com/your-org/local-pulse.git
cd local-pulse
poetry install

# For M1/M2 Macs, you might need:
export ARCHFLAGS="-arch arm64"
poetry install
```

### Linux (Ubuntu/Debian)

```bash
# Install system dependencies
sudo apt update
sudo apt install python3.11 python3.11-venv python3-pip curl

# Install Poetry
curl -sSL https://install.python-poetry.org | python3 -

# Add Poetry to PATH
export PATH="$HOME/.local/bin:$PATH"
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc

# Clone and install
git clone https://github.com/your-org/local-pulse.git
cd local-pulse
poetry install
```

### Windows

```powershell
# Install Python from python.org or Microsoft Store
# Install Poetry
(Invoke-WebRequest -Uri https://install.python-poetry.org -UseBasicParsing).Content | py -

# Clone and install
git clone https://github.com/your-org/local-pulse.git
cd local-pulse
poetry install

# Activate environment
poetry shell
```

## Dependency Installation

### Core Dependencies

Local Pulse requires these core dependencies:

```toml
[tool.poetry.dependencies]
python = "^3.9"
opencv-python-headless = "^4.8.1"  # Image processing
numpy = "^1.24.3"                  # Array operations
aiohttp = "^3.9.0"                 # Async HTTP client
pillow = "^10.0.0"                 # Image handling
python-dotenv = "^1.0.0"           # Environment variables
replicate = "^0.25.0"              # Replicate API client
scikit-learn = "^1.3.0"            # ML utilities
```

### WhatsApp Bot Dependencies

For WhatsApp bot functionality:

```toml
fastapi = "^0.100.0"              # Web framework
uvicorn = "^0.23.2"               # ASGI server
twilio = "^8.0.0"                 # WhatsApp integration
google-cloud-storage = "^2.11.0"  # Cloud storage
google-cloud-firestore = "^2.13.0" # Database
pydantic-settings = "^2.0.0"      # Configuration
```

### Development Dependencies

For development and testing:

```toml
[tool.poetry.group.dev.dependencies]
pytest = "^7.4.0"                # Testing framework
pytest-asyncio = "^0.21.0"       # Async testing
pytest-cov = "^4.1.0"            # Coverage reporting
black = "^23.0.0"                 # Code formatting
isort = "^5.12.0"                 # Import sorting
flake8 = "^6.0.0"                 # Linting
mypy = "^1.5.0"                   # Type checking
```

## Environment Setup

### API Keys Configuration

You'll need API keys from these services:

1. **OpenRouter** (for LLM analysis):

   - Sign up at [openrouter.ai](https://openrouter.ai)
   - Get your API key from the dashboard
   - Free tier includes $1 credit

2. **Replicate** (for poster detection):
   - Sign up at [replicate.com](https://replicate.com)
   - Get your API token from account settings
   - Free tier includes $5 credit

### Environment Variables

Create a `.env` file in your project root:

```bash
# Required for core functionality
OPENROUTER_API_KEY=sk-or-v1-your-openrouter-key-here
REPLICATE_API_KEY=r8_your-replicate-token-here

# Optional: For WhatsApp bot
GCP_PROJECT_ID=your-gcp-project-id
GCS_BUCKET_NAME=your-gcs-bucket-name
TWILIO_ACCOUNT_SID=your-twilio-account-sid
TWILIO_AUTH_TOKEN=your-twilio-auth-token
GOOGLE_APPLICATION_CREDENTIALS=/path/to/service-account.json

# Optional: Configuration overrides
LOG_LEVEL=INFO
CONFIDENCE_THRESHOLD=0.5
MAX_TOKENS=3000
TEMPERATURE=0.1
```

### GCP Setup (For WhatsApp Bot)

If you plan to use the WhatsApp bot:

1. **Create GCP Project**:

   - Go to [console.cloud.google.com](https://console.cloud.google.com)
   - Create a new project
   - Enable Cloud Storage and Firestore APIs

2. **Create Service Account**:

   - Go to IAM & Admin → Service Accounts
   - Create service account with Storage Admin and Firestore User roles
   - Download JSON key file

3. **Set up authentication**:
   ```bash
   export GOOGLE_APPLICATION_CREDENTIALS="/path/to/service-account.json"
   ```

## Verification

### Basic Functionality Test

```bash
# Test core import
poetry run python -c "import local_pulse; print('✅ Core module imported')"

# Test with example image
poetry run python e2e_pipeline.py example/example_image.JPG

# Expected output: JSON file created in parsed_events/
```

### API Keys Test

```bash
# Test API connectivity
poetry run python -c "
import asyncio
import local_pulse

async def test():
    result = await local_pulse.analyze_poster('example/example_image.JPG')
    print('✅ API keys working!' if result['success'] else '❌ API issue')

asyncio.run(test())
"
```

### WhatsApp Bot Test

```bash
# Start development server
poetry run uvicorn local_pulse.app.main:app --reload

# Test health endpoint
curl http://localhost:8000/health
# Expected: {"status":"ok"}
```

### Full Test Suite

```bash
# Run all tests
poetry run pytest

# Run with coverage
poetry run pytest --cov=local_pulse --cov-report=html

# Run specific test categories
poetry run pytest tests/unit/        # Unit tests
poetry run pytest tests/integration/ # Integration tests
```

## Troubleshooting Installation

### Common Issues

#### Poetry Installation Issues

**Issue**: `poetry: command not found`

**Solution**:

```bash
# Add Poetry to PATH
export PATH="$HOME/.local/bin:$PATH"
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc
source ~/.bashrc

# Or reinstall Poetry
curl -sSL https://install.python-poetry.org | python3 -
```

#### Python Version Issues

**Issue**: `python version not supported`

**Solution**:

```bash
# Install correct Python version
# macOS
brew install python@3.11

# Ubuntu
sudo apt install python3.11 python3.11-venv

# Update Poetry to use correct Python
poetry env use python3.11
poetry install
```

#### OpenCV Installation Issues

**Issue**: OpenCV installation fails

**Solution**:

```bash
# macOS
brew install opencv

# Ubuntu
sudo apt install python3-opencv

# Or use headless version (included in requirements)
pip install opencv-python-headless
```

#### Memory Issues During Installation

**Issue**: Installation runs out of memory

**Solution**:

```bash
# Increase pip timeout and use no-cache
pip install --no-cache-dir -r requirements.txt

# Or install dependencies individually
poetry add opencv-python-headless
poetry add numpy
# ... continue with other packages
```

### Platform-Specific Issues

#### macOS M1/M2 Issues

**Issue**: Architecture conflicts

**Solution**:

```bash
# Set architecture flags
export ARCHFLAGS="-arch arm64"
poetry install

# Or use Rosetta for compatibility
arch -x86_64 poetry install
```

#### Windows Path Issues

**Issue**: Long path names or permission errors

**Solution**:

```powershell
# Enable long paths in Windows
# Run as Administrator
New-ItemProperty -Path "HKLM:\SYSTEM\CurrentControlSet\Control\FileSystem" -Name "LongPathsEnabled" -Value 1 -PropertyType DWORD -Force

# Use shorter path
cd C:\
git clone https://github.com/your-org/local-pulse.git lp
cd lp
poetry install
```

#### Linux Permission Issues

**Issue**: Permission denied errors

**Solution**:

```bash
# Fix Poetry permissions
chmod +x ~/.local/bin/poetry

# Fix Python permissions
sudo chown -R $USER:$USER ~/.local/

# Use virtual environment
python3 -m venv venv
source venv/bin/activate
pip install -e .
```

## Performance Optimization

### Optimized Installation

```bash
# Use faster package resolution
poetry config solver.lazy-wheel true

# Use parallel installation
poetry config installer.parallel true

# Use system git (faster than Poetry's git)
poetry config virtualenvs.prefer-active-python true
```

### Minimal Installation

For production environments where you only need core functionality:

```bash
# Install only production dependencies
poetry install --only=main

# Or with pip
pip install -r requirements-minimal.txt
```

### Docker Optimization

```dockerfile
# Multi-stage build for smaller images
FROM python:3.11-slim as builder
COPY pyproject.toml poetry.lock ./
RUN pip install poetry && poetry export -f requirements.txt --output requirements.txt

FROM python:3.11-slim
COPY --from=builder requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
CMD ["uvicorn", "local_pulse.app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

## Next Steps

After successful installation:

1. **Configure API keys**: Follow the [Service Setup Guide](./service-setup.md)
2. **Try the Quick Start**: Complete the [Quick Start Guide](./quick-start.md)
3. **Explore interfaces**: Check out [WhatsApp Bot](../user-guides/whatsapp-bot.md) or [Python API](../user-guides/python-api.md)
4. **Development**: Set up [Development Environment](../development/setup.md)

## Getting Help

If you encounter issues:

1. **Check the logs**: Enable verbose logging with `LOG_LEVEL=DEBUG`
2. **Review dependencies**: Ensure all requirements are met
3. **Test incrementally**: Start with basic functionality first
4. **Consult troubleshooting**: [Common Issues](../troubleshooting/common-issues.md)
5. **Ask for help**: [GitHub Discussions](https://github.com/your-org/local-pulse/discussions)

---

**Installation Time**: 5-15 minutes  
**Disk Space Required**: ~500MB (with dependencies)  
**Supported Platforms**: macOS, Linux, Windows  
**Python Versions**: 3.9, 3.10, 3.11, 3.12
