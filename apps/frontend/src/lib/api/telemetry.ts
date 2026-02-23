import { api } from './client';
import { authHeadersFromOptionalToken } from './session';

export interface ProductTelemetryRequest {
  event_name: string;
  route: string;
  anon_id?: string | null;
  query?: string | null;
  results_count?: number | null;
  status?: 'success' | 'error' | null;
  error_message?: string | null;
  timezone?: string | null;
  device_type?: string | null;
  browser?: string | null;
  language?: string | null;
  referrer?: string | null;
  utm_source?: string | null;
  utm_medium?: string | null;
  utm_campaign?: string | null;
  utm_term?: string | null;
  utm_content?: string | null;
  event_properties?: Record<string, unknown> | null;
}

export async function trackProductTelemetry(
  request: ProductTelemetryRequest,
  token?: string
): Promise<void> {
  const headers = authHeadersFromOptionalToken(token);
  await api.post<void>('/events/telemetry', request, { headers });
}

export interface DeleteTelemetryRequest {
  anon_id: string;
}

export async function deleteTelemetry(
  request: DeleteTelemetryRequest,
  token?: string
): Promise<void> {
  const headers = authHeadersFromOptionalToken(token);
  await api.post<void>('/events/telemetry/delete', request, { headers });
}
