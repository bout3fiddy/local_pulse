import { showToast } from "@design-system/components/solidui/toast";

import { copyWithToast } from "@/lib/clipboard/copyWithToast";

export async function copyMcpText(
  value: string,
  successMessage: string,
): Promise<void> {
  await copyWithToast({
    value,
    successMessage,
    errorMessage: "Clipboard write failed. Copy manually from the block.",
    onSuccess: (message) => {
      showToast({
        title: "Copied",
        description: message,
        variant: "success",
      });
    },
    onError: (message) => {
      showToast({
        title: "Copy failed",
        description: message,
        variant: "error",
      });
    },
  });
}
