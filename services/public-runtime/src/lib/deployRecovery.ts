const DEPLOY_RECOVERY_STORAGE_KEY = 'localpulse.deploy-recovery-url';

const RECOVERABLE_DEPLOY_FAILURE_PATTERNS = [
  /Failed to fetch dynamically imported module/i,
  /Importing a module script failed/i,
  /error loading dynamically imported module/i,
  /ChunkLoadError/i,
  /Loading CSS chunk .* failed/i,
];

interface StorageLike {
  getItem: (key: string) => string | null;
  setItem: (key: string, value: string) => void;
  removeItem: (key: string) => void;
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

export function isRecoverableDeployFailure(error: unknown): boolean {
  const message = getErrorMessage(error);
  if (!message) {
    return false;
  }

  return RECOVERABLE_DEPLOY_FAILURE_PATTERNS.some((pattern) => pattern.test(message));
}

export function attemptDeployRecovery(
  currentUrl: string,
  storage: StorageLike,
  reload: () => void,
): boolean {
  const lastRecoveredUrl = storage.getItem(DEPLOY_RECOVERY_STORAGE_KEY);
  if (lastRecoveredUrl === currentUrl) {
    return false;
  }

  storage.setItem(DEPLOY_RECOVERY_STORAGE_KEY, currentUrl);
  reload();
  return true;
}

export function clearDeployRecoveryFlag(storage: StorageLike): void {
  storage.removeItem(DEPLOY_RECOVERY_STORAGE_KEY);
}

export function installDeployRecoveryHandlers(win: Window = window): () => void {
  const reloadOnce = (error: unknown) => {
    if (!isRecoverableDeployFailure(error)) {
      return;
    }

    const currentUrl = `${win.location.pathname}${win.location.search}${win.location.hash}`;
    attemptDeployRecovery(currentUrl, win.sessionStorage, () => win.location.reload());
  };

  const onError = (event: ErrorEvent) => {
    reloadOnce(event.error ?? event.message);
  };

  const onUnhandledRejection = (event: PromiseRejectionEvent) => {
    reloadOnce(event.reason);
  };

  win.addEventListener('error', onError);
  win.addEventListener('unhandledrejection', onUnhandledRejection);

  return () => {
    win.removeEventListener('error', onError);
    win.removeEventListener('unhandledrejection', onUnhandledRejection);
  };
}
