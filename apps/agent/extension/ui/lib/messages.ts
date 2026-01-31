export type ExtensionMessage = {
  type: string;
  payload?: Record<string, unknown>;
};

export function sendMessage<T = unknown>(message: ExtensionMessage): Promise<T> {
  return new Promise((resolve) => {
    chrome.runtime.sendMessage(message, (response) => resolve(response));
  });
}
