export type AuthState = {
  accessToken?: string | null;
  refreshToken?: string | null;
  expiresAt?: number | null;
  tokenType?: string | null;
  userEmail?: string | null;
};

export type RunEntry = {
  runId: string;
  status: string;
  mode: 'agentic' | 'manual';
  draftId: string | null;
  idempotencyHit?: boolean;
  postUrl?: string | null;
  createdAt?: string | null;
  draftStatus?: string | null;
  draftMetadata?: Record<string, unknown> | null;
  progress?: number | null;
  errorMessage?: string | null;
};
