import { api } from './client';
import type { ConsentStatusResponse, ConsentUpdateRequest } from '@/lib/consentTypes';

export async function fetchConsentStatus(): Promise<ConsentStatusResponse> {
  return api.get<ConsentStatusResponse>('/consent');
}

export async function updateConsentPreferences(
  request: ConsentUpdateRequest
): Promise<ConsentStatusResponse> {
  return api.post<ConsentStatusResponse>('/consent', request);
}
