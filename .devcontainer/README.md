# Local Pulse Devcontainer

Multi-agent development sandbox with OpenCode, Claude, and Codex.

## Agent Sandboxes

All three agents run with their "dangerous" flags pre-configured:

| Command | Alias | Underlying Command |
|---------|-------|-------------------|
| `opencode-sandbox` | `os` | opencode sandbox mode |
| `claude-sandbox` | `cs` | `claude --dangerously-skip-permissions` |
| `codex-sandbox` | `xs` | `codex --dangerously-bypass-approvals-and-sandbox` |

## Quick Start

### Build and Run

```bash
# Build the container
docker build -f .devcontainer/Dockerfile -t local-pulse-sandbox .

# Run interactively
docker run -it --rm \
  -v $(pwd):/workspace \
  -v ~/.opencode:/home/node/.opencode \
  -v ~/.claude:/home/node/.claude \
  -v ~/.codex:/home/node/.codex \
  -v ~/.config/gh:/home/node/.config/gh \
  -v ~/.gitconfig:/home/node/.gitconfig:ro \
  -w /workspace \
  local-pulse-sandbox \
  zsh
```

### Using devcontainer CLI

```bash
# Install devcontainer CLI
npm install -g @devcontainers/cli

# Build and start
devcontainer up --workspace-folder .

# Execute command
devcontainer exec --workspace-folder . opencode-sandbox

# Or get a shell
devcontainer exec --workspace-folder . zsh
```

### Host wrappers (recommended)

```bash
# Run agents inside the devcontainer from the host
./.devcontainer/opencode-sandbox
./.devcontainer/claude-sandbox
./.devcontainer/codex-sandbox
```

## What's Included

### AI Agents
- **OpenCode** - with sandbox mode
- **Claude Code** - Anthropic's CLI agent
- **Codex** - OpenAI's CLI agent

### Development Tools
- **Bun** - Fast JS runtime/package manager
- **uv** - Fast Python package manager
- **Node.js 20** - JavaScript runtime
- **Playwright** - Browser automation (Chromium)
- **Supabase CLI** - Local database
- **Git Delta** - Beautiful diffs
- **ZSH** - Enhanced shell with fzf, git plugins

## Host ↔ Container Networking

- **Host → container**: The app must bind to `0.0.0.0:3000` inside the container. With `forwardPorts` enabled (or `-p 3000:3000` for `docker run`), you can open `http://localhost:3000` on the host.
- **Container → host**: Use `http://host.docker.internal:3000` on Docker Desktop (macOS/Windows). On Linux, add `--add-host=host.docker.internal:host-gateway` (e.g., via `"runArgs"` in `devcontainer.json`).

## Shell Aliases

```bash
# Agents (optional aliases you can add in your shell while in this repo)
alias os='./.devcontainer/opencode-sandbox'
alias cs='./.devcontainer/claude-sandbox'
alias xs='./.devcontainer/codex-sandbox'

# Development
dev   # bun run dev
test  # uv run pytest
lint  # uv run ruff check .

# Supabase
sb-start   # supabase start
sb-stop    # supabase stop
sb-status  # supabase status

# Git (with delta)
gd    # git diff
gs    # git status
gl    # git log --oneline --graph
```

## Port Forwarding

| Port | Service |
|------|---------|
| 3000 | Frontend |
| 8000 | Ingestion API |
| 8001 | Frontend API |
| 8082 | Model Service |
| 9222 | Chrome DevTools |
| 54321-54324 | Supabase |

## Security Note

This container runs as a non-root user with passwordless sudo and dangerous flags enabled for all agents. Only use in trusted environments where you control the code being executed.
