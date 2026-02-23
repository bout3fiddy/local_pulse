import { api } from '@/lib/api';
import { authHeadersFromOptionalToken } from './session';

export interface UpdateProfileRequest {
  display_name?: string;
  cities?: string[];
  avatar_path?: string | null;
  onboarding_prompted_at?: string | null;
}

export interface UpdateProfileResponse {
  display_name: string | null;
  avatar_url: string | null;
  avatar_path?: string | null;
  cities: string[];
  onboarding_prompted_at?: string | null;
}

export interface UploadAvatarResponse {
  avatar_path: string;
  avatar_url: string;
}

export interface OnboardingPromptResponse {
  onboarding_prompted_at: string | null;
}

export async function updateUserProfile(
  request: UpdateProfileRequest,
  token?: string
): Promise<UpdateProfileResponse> {
  const headers = authHeadersFromOptionalToken(token);
  return api.put<UpdateProfileResponse>('/users/profile', request, { headers });
}

export async function uploadUserAvatar(
  file: File,
  token?: string
): Promise<UploadAvatarResponse> {
  const headers = authHeadersFromOptionalToken(token);
  const formData = new FormData();
  formData.append('file', file);
  return api.upload<UploadAvatarResponse>('/users/avatar', formData, { headers });
}

export async function markOnboardingPrompted(
  token?: string
): Promise<OnboardingPromptResponse> {
  const headers = authHeadersFromOptionalToken(token);
  return api.post<OnboardingPromptResponse>('/users/onboarding/prompted', undefined, { headers });
}
