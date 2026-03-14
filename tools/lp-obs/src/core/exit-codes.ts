export const EXIT_CODES = {
  success: 0,
  partial: 10,
  hardFailure: 20,
  usageOrConfig: 30,
} as const;

export type ExitClassification = keyof typeof EXIT_CODES;

export function getExitSummary(classification: ExitClassification): string {
  switch (classification) {
    case "success":
      return "All requested sections completed successfully.";
    case "partial":
      return "One or more sections were unavailable or returned warnings.";
    case "hardFailure":
      return "Execution failed after command parsing and profile resolution.";
    case "usageOrConfig":
      return "Invocation or configuration is invalid.";
  }
}
