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

interface StorageLike {
  getItem: (key: string) => string | null;
  setItem: (key: string, value: string) => void;
  removeItem: (key: string) => void;
}

interface DeployFailureContext {
  source?: string | null;
}

type RecoveryKeyStore = Record<string, true>;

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
  const sourceFields = ['url', 'request', 'src', 'filename', 'stack'] as const;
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

function readRecoveryKeyStore(storage: StorageLike): RecoveryKeyStore {
  const rawValue = storage.getItem(DEPLOY_RECOVERY_STORAGE_KEY);
  if (!rawValue) {
    return {};
  }

  try {
    const parsed = JSON.parse(rawValue) as unknown;
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
      return {};
    }

    return Object.fromEntries(
      Object.entries(parsed).filter(
        ([key, value]) => typeof key === 'string' && value === true,
      ),
    );
  } catch {
    return { [rawValue]: true };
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
): boolean {
  const recoveryKey = buildRecoveryKey(buildId, currentUrl);
  const recoveryKeys = readRecoveryKeyStore(storage);
  if (recoveryKeys[recoveryKey]) {
    return false;
  }

  recoveryKeys[recoveryKey] = true;
  storage.setItem(DEPLOY_RECOVERY_STORAGE_KEY, JSON.stringify(recoveryKeys));
  reload();
  return true;
}

export function installDeployRecoveryHandlers(
  buildId: string,
  win: Window = window,
): () => void {
  const reloadOnce = (error: unknown, source?: string | null) => {
    if (!isRecoverableDeployFailure(error, { source })) {
      return;
    }

    const currentUrl = `${win.location.pathname}${win.location.search}${win.location.hash}`;
    attemptDeployRecovery(buildId, currentUrl, win.sessionStorage, () => win.location.reload());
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
