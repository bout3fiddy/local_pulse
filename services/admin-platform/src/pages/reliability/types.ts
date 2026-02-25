import type { SentryIssueTraceResponse } from '@/lib/analytics';

export interface TraceState {
  loading: boolean;
  data?: SentryIssueTraceResponse;
  error?: string;
}
