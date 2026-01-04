#!/bin/bash
set -e

echo "Setting up agent sandboxes..."

# Use sudo when available for system writes
SUDO=""
if [ "$(id -u)" -ne 0 ]; then
    SUDO="sudo -E"
fi

# Ensure Bun is in PATH
export PATH="$HOME/.bun/bin:$PATH"

# Install Bun if not present
if ! command -v bun >/dev/null 2>&1; then
    curl -fsSL https://bun.sh/install | bash
    export PATH="$HOME/.bun/bin:$PATH"
fi

# Install Playwright Chromium
bunx playwright install chromium

# Install chrome-devtools skill dependencies if present
SKILL_DIR="${HOME}/.opencode/skill/chrome-devtools/scripts"
if [ -d "$SKILL_DIR" ]; then
    (cd "$SKILL_DIR" && bun install)
fi

# Create agent sandbox wrappers
${SUDO} tee /usr/local/bin/claude-sandbox >/dev/null <<'EOF'
#!/bin/bash
exec claude --dangerously-skip-permissions "$@"
EOF

${SUDO} tee /usr/local/bin/codex-sandbox >/dev/null <<'EOF'
#!/bin/bash
exec codex --dangerously-bypass-approvals-and-sandbox "$@"
EOF

${SUDO} tee /usr/local/bin/opencode-sandbox >/dev/null <<'EOF'
#!/bin/bash
exec opencode "$@"
EOF

${SUDO} chmod +x /usr/local/bin/claude-sandbox
${SUDO} chmod +x /usr/local/bin/codex-sandbox
${SUDO} chmod +x /usr/local/bin/opencode-sandbox

echo "Done. Available sandboxes:"
echo "  opencode-sandbox"
echo "  claude-sandbox"
echo "  codex-sandbox"
