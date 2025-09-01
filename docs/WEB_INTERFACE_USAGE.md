# De Onderbuik v3 Web Interface Usage

This guide shows how to launch and manage the De Onderbuik v3 web interface locally.

## Quick Start

### Launch the Web Interface

```bash
# Start the web interface (interactive mode)
./de_onderbuik_webapp.sh

# Or explicitly start
./de_onderbuik_webapp.sh start
```

This will:

1. Start the web server on port 8000
2. Show server information
3. Launch an interactive menu

### Interactive Menu Options

Once the server is running, you'll see an interactive menu with these options:

1. **🌐 Open Web Interface in Browser** - Automatically opens http://localhost:8000
2. **📊 Show Server Status** - Check if server is running and show health info
3. **📝 View Server Logs** - View the last 20 lines of server logs
4. **🔄 Restart Server** - Safely restart the web server
5. **❌ Stop Server and Exit** - Clean shutdown

## Command Line Usage

### Available Commands

```bash
# Start server with interactive menu (default)
./de_onderbuik_webapp.sh start

# Stop the server
./de_onderbuik_webapp.sh stop

# Check server status
./de_onderbuik_webapp.sh status

# Follow server logs in real-time
./de_onderbuik_webapp.sh logs

# Show help
./de_onderbuik_webapp.sh help
```

### Examples

```bash
# Quick status check
./de_onderbuik_webapp.sh status

# Start and manage interactively
./de_onderbuik_webapp.sh start

# Stop when done
./de_onderbuik_webapp.sh stop
```

## Web Interface URLs

Once running, these URLs will be available:

- **Main Interface**: http://localhost:8000
- **API Documentation**: http://localhost:8000/api/docs
- **Health Check**: http://localhost:8000/health

## Features Available in Web Interface

### 🖼️ Poster Upload & Analysis

- Upload event posters for AI analysis
- Extract event details automatically
- Background processing with progress tracking

### 🔍 Event Search

- Search through extracted events
- Filter by city and other criteria
- Real-time search suggestions

### 💬 Chat Interface

- Interactive conversation with the AI
- Context-aware responses
- Streaming responses with typing effects

### 📊 System Monitoring

- Real-time system status
- Active job monitoring
- Cache hit rate statistics

## Safe Shutdown

The script provides multiple ways to safely shut down:

1. **Interactive Menu**: Choose option 5 "❌ Stop Server and Exit"
2. **Command Line**: `./de_onderbuik_webapp.sh stop`
3. **Ctrl+C**: The script handles interruption gracefully
4. **Auto-cleanup**: Server processes are cleaned up on script exit

## Troubleshooting

### Server Won't Start

```bash
# Check the logs
./de_onderbuik_webapp.sh logs

# Or view recent log entries
tail -20 web_interface.log
```

### Port Already in Use

```bash
# Stop any existing processes
./de_onderbuik_webapp.sh stop

# Then restart
./de_onderbuik_webapp.sh start
```

### Check What's Running

```bash
# Check server status
./de_onderbuik_webapp.sh status

# Or check processes manually
ps aux | grep "api.main"
```

## Development Notes

- **Auto-reload**: The server runs with `--reload` for development
- **Log Files**: Server logs are written to `web_interface.log`
- **PID Tracking**: Server PID is stored in `.web_server.pid` for safe shutdown
- **Clean Exit**: All processes are properly terminated on script exit

## Requirements

- Poetry (for dependency management)
- Python 3.11+
- Valid `.env` file with required API keys
- All dependencies installed via `poetry install`

The script will automatically check for Poetry and set up the virtual environment if needed.
