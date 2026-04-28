const DEPLOY_RECOVERY_STORAGE_KEY = 'localpulse.deploy-recovery-url';

const RECOVERABLE_DEPLOY_FAILURE_PATTERNS = [
  /error loading dynamically imported module/i,
  /ChunkLoadError/i,
  /Loading CSS chunk .* failed/i,
];
const GENERIC_DYNAMIC_IMPORT_FAILURE_PATTERNS = [
  /Failed to fetch dynamically imported module/i,
  /Importing a module script failed/i,
];
const HASHED_ASSET_PATH_PATTERN = /\/assets\/[^"')\s]+[.-][a-z0-9_-]{6,}\.(?:js|css)(?:[?#][^"')\s]*)?/iu;

const MAX_RELOAD_ATTEMPTS = 2;

interface StorageLike {
  getItem: (key: string) => string | null;
  setItem: (key: string, value: string) => void;
  removeItem: (key: string) => void;
}

interface DeployFailureContext {
  source?: string | null;
  message?: string | null;
}

export type RecoveryEventKind = 'attempted' | 'hard-reset' | 'gave-up';

export interface RecoveryEvent {
  readonly kind: RecoveryEventKind;
  readonly buildId: string;
  readonly currentUrl: string;
  readonly attempt: number;
  readonly source?: string | null;
  readonly message?: string | null;
}

export interface DeployRecoveryHooks {
  /** Telemetry sink for recovery state transitions. */
  readonly onRecoveryEvent?: (event: RecoveryEvent) => void;
  /**
   * Best-effort PWA shell reset called before the second-attempt reload.
   * Defaults to a no-op when omitted; index.tsx wires this to `hardResetPwaShell`.
   */
  readonly resetServiceWorker?: () => Promise<void>;
}

function getErrorMessage(error: unknown): string {
  if (typeof error === 'string') {
    return error;
  }
  if (error && typeof error === 'object' && 'message' in error && typeof error.message === 'string') {
    return error.message;
  }
  return '';
}

function getErrorSource(error: unknown): string {
  if (!error || typeof error !== 'object') {
    return '';
  }

  const errorRecord = error as Record<string, unknown>;
  const sourceFields = ['url', 'request', 'src', 'filename'] as const;
  for (const field of sourceFields) {
    const value = errorRecord[field];
    if (typeof value === 'string' && value) {
      return value;
    }
  }

  return '';
}

function hasHashedAssetSignal(value: string): boolean {
  if (!value) {
    return false;
  }

  return HASHED_ASSET_PATH_PATTERN.test(value);
}

function buildRecoveryKey(buildId: string, currentUrl: string): string {
  return `${buildId}:${currentUrl}`;
}

function readRecoveryAttempts(storage: StorageLike): Record<string, number> {
  const rawValue = storage.getItem(DEPLOY_RECOVERY_STORAGE_KEY);
  if (!rawValue) {
    return {};
  }

  try {
    const parsed = JSON.parse(rawValue) as unknown;
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
      return {};
    }

    const out: Record<string, number> = {};
    for (const [key, value] of Object.entries(parsed)) {
      if (typeof key !== 'string') continue;
      // Migrate legacy `true` values (pre-counter format) to a single attempt.
      if (value === true) {
        out[key] = 1;
      } else if (typeof value === 'number' && Number.isFinite(value) && value > 0) {
        out[key] = Math.floor(value);
      }
    }
    return out;
  } catch {
    return {};
  }
}

export function isRecoverableDeployFailure(
  error: unknown,
  context?: DeployFailureContext,
): boolean {
  const message = getErrorMessage(error);
  const source = context?.source ?? '';
  const signal = `${message}\n${source}\n${getErrorSource(error)}`;

  if (message && RECOVERABLE_DEPLOY_FAILURE_PATTERNS.some((pattern) => pattern.test(message))) {
    return hasHashedAssetSignal(signal);
  }

  if (message && GENERIC_DYNAMIC_IMPORT_FAILURE_PATTERNS.some((pattern) => pattern.test(message))) {
    return hasHashedAssetSignal(signal);
  }

  return !message && hasHashedAssetSignal(source);
}

export function attemptDeployRecovery(
  buildId: string,
  currentUrl: string,
  storage: StorageLike,
  reload: () => void,
  hooks: DeployRecoveryHooks = {},
  context: DeployFailureContext = {},
): boolean {
  const recoveryKey = buildRecoveryKey(buildId, currentUrl);
  const attempts = readRecoveryAttempts(storage);
  const previousCount = attempts[recoveryKey] ?? 0;
  const nextAttempt = previousCount + 1;

  const emit = (kind: RecoveryEventKind) => {
    hooks.onRecoveryEvent?.({
      kind,
      buildId,
      currentUrl,
      attempt: nextAttempt,
      source: context.source ?? null,
      message: context.message ?? null,
    });
  };

  if (nextAttempt > MAX_RELOAD_ATTEMPTS) {
    // Emit `gave-up` only on the first transition into the terminal state;
    // subsequent failures for the same `(buildId, currentUrl)` stay silent
    // so a stuck tab can't spam Sentry with duplicate events.
    if (previousCount > MAX_RELOAD_ATTEMPTS) {
      return false;
    }
    emit('gave-up');
    attempts[recoveryKey] = nextAttempt;
    storage.setItem(DEPLOY_RECOVERY_STORAGE_KEY, JSON.stringify(attempts));
    return false;
  }

  attempts[recoveryKey] = nextAttempt;
  storage.setItem(DEPLOY_RECOVERY_STORAGE_KEY, JSON.stringify(attempts));

  if (nextAttempt === 1) {
    emit('attempted');
    reload();
    return true;
  }

  // Second attempt: wipe the PWA shell (SW + caches) before reloading so a
  // mobile browser stuck on an old bundle gets a clean slate.
  emit('hard-reset');
  const reset = hooks.resetServiceWorker ?? (() => Promise.resolve());
  void reset().finally(() => {
    reload();
  });
  return true;
}

export interface InstallDeployRecoveryOptions extends DeployRecoveryHooks {
  /** Override for tests; defaults to the global `window`. */
  readonly window?: Window;
}

export function installDeployRecoveryHandlers(
  buildId: string,
  options: InstallDeployRecoveryOptions = {},
): () => void {
  const win = options.window ?? window;
  const hooks: DeployRecoveryHooks = {
    onRecoveryEvent: options.onRecoveryEvent,
    resetServiceWorker: options.resetServiceWorker,
  };
  // One chunk-load incident can fire both `error` (from the script tag) and
  // `unhandledrejection` (from the dynamic-import promise). Dedup at the
  // listener layer so a single failure consumes one retry, not two. The flag
  // is per-page-load: a real second incident after reload starts a fresh
  // context with `recoveryFired = false`.
  let recoveryFired = false;
  const reloadOnce = (error: unknown, source?: string | null) => {
    if (recoveryFired) return;
    if (!isRecoverableDeployFailure(error, { source })) {
      return;
    }

    const currentUrl = `${win.location.pathname}${win.location.search}`;
    const fired = attemptDeployRecovery(
      buildId,
      currentUrl,
      win.sessionStorage,
      () => win.location.reload(),
      hooks,
      { source: source ?? null, message: getErrorMessage(error) || null },
    );
    if (fired) recoveryFired = true;
  };

  const onError = (event: ErrorEvent) => {
    const source =
      event.filename
      || (event.target instanceof HTMLScriptElement ? event.target.src : '')
      || (event.target instanceof HTMLLinkElement ? event.target.href : '');
    reloadOnce(event.error ?? event.message, source);
  };

  const onUnhandledRejection = (event: PromiseRejectionEvent) => {
    reloadOnce(event.reason);
  };

  win.addEventListener('error', onError, true);
  win.addEventListener('unhandledrejection', onUnhandledRejection);

  return () => {
    win.removeEventListener('error', onError, true);
    win.removeEventListener('unhandledrejection', onUnhandledRejection);
  };
}
