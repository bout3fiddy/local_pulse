# syntax=docker/dockerfile:1.7

# Based on Anthropic's Claude Code devcontainer template, with:
# - Codex CLI installed
# - Passwordless sudo for the non-root user
# - NO firewall / network restrictions (internet enabled)
# - tmux installed

ARG NODE_IMAGE=node:22-bookworm-slim
FROM ${NODE_IMAGE} AS node

ARG CLAUDE_CODE_VERSION=latest
ARG CODEX_VERSION=latest

# Build-time npm defaults.
ENV NPM_CONFIG_PREFIX=/usr/local/share/npm-global \
    NPM_CONFIG_FUND=false \
    NPM_CONFIG_AUDIT=false \
    NPM_CONFIG_UPDATE_NOTIFIER=false \
    NPM_CONFIG_PROGRESS=false \
    NPM_CONFIG_CACHE=/root/.npm \
    PATH="/usr/local/share/npm-global/bin:${PATH}"

RUN mkdir -p /usr/local/share/npm-global

# Install Claude Code + Codex CLI + pnpm in the node stage for faster rebuilds.
RUN --mount=type=cache,target=/root/.npm \
  npm install -g \
    "@anthropic-ai/claude-code@${CLAUDE_CODE_VERSION}" \
    "@openai/codex@${CODEX_VERSION}" \
    "agent-browser" \
  && corepack enable --install-directory /usr/local/share/npm-global/bin \
  && corepack prepare pnpm@latest --activate

FROM ubuntu:25.10

ARG TZ
ENV TZ="${TZ}"

ARG CLAUDE_CODE_VERSION=latest
ARG CODEX_VERSION=latest

# Install common dev tools.
# Note: we intentionally do NOT install iptables/ipset or ship a firewall script.
RUN --mount=type=cache,target=/var/cache/apt,sharing=locked \
  apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    curl \
    less \
    procps \
    sudo \
    zsh \
    fish \
    unzip \
    openssh-client \
    jq \
    vim \
    tmux \
    ncurses-term \
    git \
    ripgrep \
    zoxide \
    fd-find \
    gnupg \
    build-essential \
    libasound2t64 \
    libatk-bridge2.0-0 \
    libatk1.0-0 \
    libcups2 \
    libdbus-1-3 \
    libdrm2 \
    libgbm1 \
    libgtk-3-0 \
    libnspr4 \
    libnss3 \
    libpango-1.0-0 \
    libpangocairo-1.0-0 \
    libx11-xcb1 \
    libxcomposite1 \
    libxdamage1 \
    libxfixes3 \
    libxkbcommon0 \
    libxrandr2 \
  && rm -rf /var/lib/apt/lists/*
RUN if command -v fdfind >/dev/null 2>&1 && [ ! -e /usr/local/bin/fd ]; then \
    ln -s /usr/bin/fdfind /usr/local/bin/fd; \
  fi

# Install Google Cloud CLI via the official apt repo (Linuxbrew cask is not supported).
RUN --mount=type=cache,target=/var/cache/apt,sharing=locked \
  apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    curl \
    gnupg \
  && mkdir -p /etc/apt/keyrings \
  && curl -fsSL https://packages.cloud.google.com/apt/doc/apt-key.gpg \
    | gpg --dearmor -o /etc/apt/keyrings/cloud.google.gpg \
  && echo "deb [signed-by=/etc/apt/keyrings/cloud.google.gpg] https://packages.cloud.google.com/apt cloud-sdk main" \
    > /etc/apt/sources.list.d/google-cloud-sdk.list \
  && apt-get update && apt-get install -y --no-install-recommends \
    google-cloud-cli \
  && rm -rf /var/lib/apt/lists/*

# Bring in node + npm from the official node image (fast, no apt deps).
COPY --from=node /usr/local/ /usr/local/
RUN node -v && npm -v

# Ensure git worktrees use relative paths by default.
RUN git config --system worktree.useRelativePaths true \
  && git config --system --add safe.directory /workspace

RUN if ! id -u "node" >/dev/null 2>&1; then \
    useradd -m -s /usr/bin/fish "node"; \
  fi

# Ensure default node user has access to the global npm prefix.
RUN mkdir -p /usr/local/share/npm-global \
  && chown -R "node:node" /usr/local/share

# Persist shell history across container rebuilds.
RUN mkdir -p /commandhistory \
  && touch /commandhistory/.bash_history /commandhistory/.zsh_history \
  && chown -R "node:node" /commandhistory \
  && cat >/etc/profile.d/00-commandhistory.sh <<'EOF'
# Persist interactive shell history in /commandhistory.
if [ -d /commandhistory ]; then
  export HISTSIZE=100000
  export HISTFILESIZE=200000

  if [ -n "${BASH_VERSION:-}" ]; then
    export HISTFILE=/commandhistory/.bash_history
    shopt -s histappend 2>/dev/null || true
    PROMPT_COMMAND="history -a; ${PROMPT_COMMAND:-}"
  fi

  if [ -n "${ZSH_VERSION:-}" ]; then
    export HISTFILE=/commandhistory/.zsh_history
    export SAVEHIST=200000
    setopt APPEND_HISTORY INC_APPEND_HISTORY SHARE_HISTORY HIST_IGNORE_ALL_DUPS HIST_REDUCE_BLANKS
  fi
fi
EOF

RUN echo '. /etc/profile.d/00-commandhistory.sh' >> /etc/bash.bashrc \
  && touch /etc/zsh/zshrc \
  && echo 'source /etc/profile.d/00-commandhistory.sh' >> /etc/zsh/zshrc

# Helpful marker for shell prompts / scripts.
ENV DEVCONTAINER=true

# Homebrew (Linuxbrew) setup.
ENV HOMEBREW_PREFIX=/home/linuxbrew/.linuxbrew \
    HOMEBREW_CELLAR=/home/linuxbrew/.linuxbrew/Cellar \
    HOMEBREW_REPOSITORY=/home/linuxbrew/.linuxbrew/Homebrew \
    HOMEBREW_NO_ANALYTICS=1 \
    HOMEBREW_NO_ENV_HINTS=1

# Create workspace + agent config dirs and set permissions.
RUN mkdir -p /workspace /home/node/.claude /home/node/.codex /home/node/.npm /home/node/.config/fish \
  && touch /home/node/.zshrc \
  && chown -R node:node /workspace /home/node/.claude /home/node/.codex /home/node/.npm /home/node/.config /home/node/.zshrc

# Prepare Linuxbrew directory for the node user.
RUN mkdir -p /home/linuxbrew/.linuxbrew \
  && chown -R node:node /home/linuxbrew

WORKDIR /workspace

# Install global packages.
ENV NPM_CONFIG_PREFIX=/usr/local/share/npm-global
ENV PATH="/home/linuxbrew/.linuxbrew/bin:/home/linuxbrew/.linuxbrew/sbin:/home/linuxbrew/.linuxbrew/opt/libpq/bin:/home/linuxbrew/.linuxbrew/share/google-cloud-sdk/bin:/home/node/.local/bin:${PATH}:/usr/local/share/npm-global/bin"
ENV NPM_CONFIG_FUND=false \
    NPM_CONFIG_AUDIT=false \
    NPM_CONFIG_UPDATE_NOTIFIER=false \
    NPM_CONFIG_PROGRESS=false

# Switch to non-root for normal dev.
USER node

# Runtime npm cache should be writable by node.
ENV NPM_CONFIG_CACHE=/home/node/.npm

# Default shell + editor.
ENV HOME=/home/node
ENV XDG_CONFIG_HOME=/home/node/.config
ENV SHELL=/usr/bin/fish
ENV EDITOR=vim
ENV VISUAL=vim

# Install Homebrew (Linuxbrew) + CLI tools.
RUN NONINTERACTIVE=1 /bin/bash -lc "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)" \
  && brew update --force --quiet \
  && brew tap oven-sh/bun \
  && brew tap supabase/tap \
  && brew install \
    gh \
    docker \
    docker-compose \
    docker-buildx \
    bun \
    uv \
    lsof \
    libpq \
    supabase

# Install agent-browser managed Chromium.
RUN agent-browser install

# Preinstall managed Python for uv.
RUN uv python install 3.12

# Ensure python3.12 exists on PATH for scripts that require it.
RUN mkdir -p /home/node/.local/bin \
  && cat >/home/node/.local/bin/python3.12 <<'EOF'
#!/usr/bin/env bash
exec "$(uv python find 3.12)" "$@"
EOF
RUN chmod +x /home/node/.local/bin/python3.12

# Preinstall common Python tooling.
RUN uv tool install ruff \
  && uv tool install pytest \
  && uv tool install mypy \
  && uv tool install prek

# Passwordless sudo for the non-root user (for unattended / automation workflows).
USER root
RUN echo "node ALL=(root) NOPASSWD: ALL" > /etc/sudoers.d/yolo \
  && chmod 0440 /etc/sudoers.d/yolo

USER node
