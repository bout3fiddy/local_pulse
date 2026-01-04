# Multi-agent development container
# Supports: opencode-sandbox, zclaude, codex
# Based on Playwright image for browser automation support

FROM mcr.microsoft.com/playwright:v1.52.0-noble

ARG TZ
ENV TZ="${TZ}"

ARG CLAUDE_CODE_VERSION=latest
ARG CODEX_VERSION=latest
ARG GIT_DELTA_VERSION=0.18.2
ARG ZSH_IN_DOCKER_VERSION=1.2.0
ARG USERNAME=node
ARG USER_UID=1000
ARG USER_GID=1000

# Install essential dev tools
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    curl \
    wget \
    less \
    git \
    procps \
    sudo \
    fzf \
    zsh \
    man-db \
    unzip \
    gnupg2 \
    openssh-client \
    gh \
    jq \
    nano \
    vim \
    tmux \
    dnsutils \
    python3 \
    python3-pip \
    python3-venv \
  && apt-get clean \
  && rm -rf /var/lib/apt/lists/*

# Create non-root user for day-to-day work
RUN if ! getent group "${USER_GID}" >/dev/null 2>&1; then groupadd --gid "${USER_GID}" "${USERNAME}"; fi \
  && if ! id -u "${USERNAME}" >/dev/null 2>&1; then \
    if getent passwd "${USER_UID}" >/dev/null 2>&1; then \
      useradd -m -s /bin/zsh "${USERNAME}"; \
    else \
      useradd -m -s /bin/zsh --uid "${USER_UID}" --gid "${USER_GID}" "${USERNAME}"; \
    fi; \
  fi

# Set up command history persistence
RUN SNIPPET="export PROMPT_COMMAND='history -a' && export HISTFILE=/commandhistory/.bash_history" \
  && mkdir -p /commandhistory \
  && touch /commandhistory/.bash_history \
  && chmod 777 /commandhistory

# Marker for scripts to detect devcontainer environment
ENV DEVCONTAINER=true

# Create workspace and config directories
RUN mkdir -p /workspace \
    "/home/${USERNAME}/.claude" \
    "/home/${USERNAME}/.codex" \
    "/home/${USERNAME}/.opencode" \
    "/home/${USERNAME}/.config/opencode" \
    "/home/${USERNAME}/.local/share/opencode" \
    "/home/${USERNAME}/.local/state" \
  && chown -R "${USERNAME}:${USER_GID}" /workspace \
    "/home/${USERNAME}/.claude" \
    "/home/${USERNAME}/.codex" \
    "/home/${USERNAME}/.opencode" \
    "/home/${USERNAME}/.config/opencode" \
    "/home/${USERNAME}/.local/share/opencode" \
    "/home/${USERNAME}/.local/state"

WORKDIR /workspace

# Install git-delta for better diffs
RUN ARCH="$(dpkg --print-architecture)" \
  && wget -q "https://github.com/dandavison/delta/releases/download/${GIT_DELTA_VERSION}/git-delta_${GIT_DELTA_VERSION}_${ARCH}.deb" \
  && dpkg -i "git-delta_${GIT_DELTA_VERSION}_${ARCH}.deb" \
  && rm "git-delta_${GIT_DELTA_VERSION}_${ARCH}.deb"

# Configure git to use delta
RUN git config --system core.pager "delta" \
  && git config --system interactive.diffFilter "delta --color-only" \
  && git config --system delta.navigate "true" \
  && git config --system delta.light "false" \
  && git config --system merge.conflictstyle "diff3" \
  && git config --system diff.colorMoved "default"

# Install Bun (fast JavaScript runtime/package manager)
RUN curl -fsSL https://bun.sh/install | bash \
  && ln -s /root/.bun/bin/bun /usr/local/bin/bun \
  && ln -s /root/.bun/bin/bunx /usr/local/bin/bunx

# Install Node.js 20 via NodeSource
RUN curl -fsSL https://deb.nodesource.com/setup_20.x | bash - \
  && apt-get install -y nodejs \
  && apt-get clean \
  && rm -rf /var/lib/apt/lists/*

# Install uv (fast Python package manager)
RUN curl -LsSf https://astral.sh/uv/install.sh | sh \
  && ln -s /root/.cargo/bin/uv /usr/local/bin/uv

# Install global npm packages: Claude Code, Codex, pnpm
RUN npm install -g "@anthropic-ai/claude-code@${CLAUDE_CODE_VERSION}" \
  && npm install -g "@openai/codex@${CODEX_VERSION}" \
  && npm install -g pnpm

# Default shell and editor
ENV SHELL=/bin/zsh
ENV EDITOR=nano
ENV VISUAL=nano

# Playwright browsers path (already installed in base image)
ENV PLAYWRIGHT_BROWSERS_PATH=/ms-playwright

# Ensure Playwright Chromium is installed (idempotent)
RUN npx playwright install chromium --with-deps || true

# Passwordless sudo for the non-root user
RUN echo "${USERNAME} ALL=(root) NOPASSWD: ALL" > /etc/sudoers.d/${USERNAME} \
  && chmod 0440 /etc/sudoers.d/${USERNAME}

# Switch to non-root user for shell setup
USER ${USERNAME}

# ZSH enhancements with plugins
RUN sh -c "$(wget -qO- https://github.com/deluan/zsh-in-docker/releases/download/v${ZSH_IN_DOCKER_VERSION}/zsh-in-docker.sh)" -- \
    -p git \
    -p fzf \
    -a "source /usr/share/doc/fzf/examples/key-bindings.zsh" \
    -a "source /usr/share/doc/fzf/examples/completion.zsh" \
    -a "export PROMPT_COMMAND='history -a' && export HISTFILE=/commandhistory/.bash_history" \
    -x
