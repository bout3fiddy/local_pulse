type CopyNotifier = (message: string) => void;
type ClipboardWriter = (value: string) => Promise<void>;

export interface CopyWithToastOptions {
  value: string;
  successMessage: string;
  errorMessage: string;
  unavailableMessage?: string;
  onSuccess: CopyNotifier;
  onError: CopyNotifier;
  writeText?: ClipboardWriter;
}

const resolveClipboardWriter = (): ClipboardWriter | null => {
  if (typeof navigator === 'undefined') {
    return null;
  }

  const writeText = navigator.clipboard?.writeText;
  if (!writeText) {
    return null;
  }

  return (value: string) => navigator.clipboard.writeText(value);
};

export async function copyWithToast(options: CopyWithToastOptions): Promise<boolean> {
  const writeText = options.writeText ?? resolveClipboardWriter();

  if (!writeText) {
    options.onError(options.unavailableMessage ?? options.errorMessage);
    return false;
  }

  try {
    await writeText(options.value);
    options.onSuccess(options.successMessage);
    return true;
  } catch {
    options.onError(options.errorMessage);
    return false;
  }
}
