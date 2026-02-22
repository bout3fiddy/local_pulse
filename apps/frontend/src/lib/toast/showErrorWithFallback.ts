type ErrorNotifier = (message: string) => void;

const resolveErrorMessage = (error: unknown, fallbackMessage: string): string => {
  if (error instanceof Error) {
    return error.message;
  }
  return fallbackMessage;
};

export function showErrorWithFallback(
  error: unknown,
  fallbackMessage: string,
  onError: ErrorNotifier,
): string {
  const message = resolveErrorMessage(error, fallbackMessage);
  onError(message);
  return message;
}
