type SupabaseSession = {
  access_token?: string;
  refresh_token?: string;
  expires_at?: number;
  token_type?: string;
  user?: { email?: string };
  currentSession?: SupabaseSession;
};

function extractSessionFromStorage(): SupabaseSession | null {
  const keys = Object.keys(localStorage || {});
  for (const key of keys) {
    if (!key.startsWith('sb-') || !key.endsWith('-auth-token')) {
      continue;
    }
    try {
      const raw = localStorage.getItem(key);
      if (!raw) continue;
      const value = JSON.parse(raw) as SupabaseSession;
      if (value && value.access_token) {
        return value;
      }
      if (value && value.currentSession && value.currentSession.access_token) {
        return value.currentSession;
      }
    } catch {
      // Ignore malformed auth entries.
    }
  }
  return null;
}

function hasExtensionAuthFlag(): boolean {
  const params = new URLSearchParams(window.location.search);
  return params.get('extension_auth') === '1';
}

async function fetchBypassConfig(): Promise<
  | {
      auth_bypass?: boolean;
      auth_bypass_token?: string;
      auth_bypass_user?: { id?: string; email?: string };
    }
  | null
> {
  try {
    const response = await fetch(`${window.location.origin}/api/auth/config`, {
      credentials: 'same-origin',
    });
    if (!response.ok) {
      return null;
    }
    const payload = (await response.json()) as {
      auth_bypass?: boolean;
      auth_bypass_token?: string;
      auth_bypass_user?: { id?: string; email?: string };
    };
    if (!payload || !payload.auth_bypass || !payload.auth_bypass_token) {
      return null;
    }
    return payload;
  } catch {
    return null;
  }
}

function captureBypassSession(config: {
  auth_bypass_token?: string;
  auth_bypass_user?: { id?: string; email?: string };
}): boolean {
  if (!config || !config.auth_bypass_token) {
    return false;
  }
  chrome.runtime.sendMessage(
    {
      type: 'auth:capture',
      payload: {
        access_token: config.auth_bypass_token,
        refresh_token: null,
        expires_at: null,
        token_type: 'bearer',
        user: config.auth_bypass_user || null,
      },
    },
    () => {}
  );
  return true;
}

function captureSessionIfAvailable(): boolean {
  const session = extractSessionFromStorage();
  if (!session || !session.access_token) {
    return false;
  }
  chrome.runtime.sendMessage({ type: 'auth:capture', payload: session }, () => {});
  return true;
}

function beginAuthCapture(): void {
  if (!hasExtensionAuthFlag()) {
    return;
  }
  if (captureSessionIfAvailable()) {
    return;
  }

  let attempts = 0;
  const maxAttempts = 20;
  const interval = window.setInterval(() => {
    attempts += 1;
    if (captureSessionIfAvailable()) {
      window.clearInterval(interval);
      return;
    }
    if (attempts >= maxAttempts) {
      window.clearInterval(interval);
    }
  }, 1000);

  void fetchBypassConfig().then((config) => {
    if (config) {
      captureBypassSession(config);
    }
  });
}

beginAuthCapture();
