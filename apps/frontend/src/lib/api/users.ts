import { api } from '@/lib/api';
import { buildAuthHeaders } from './auth';

export interface UpdateProfileRequest {
  display_name: string;
  cities: string[];
  avatar_path?: string | null;
}

export interface UpdateProfileResponse {
  display_name: string | null;
  avatar_url: string | null;
  avatar_path?: string | null;
  cities: string[];
}

export interface UploadAvatarResponse {
  avatar_path: string;
  avatar_url: string;
}

export async function updateUserProfile(
  request: UpdateProfileRequest,
  token?: string
): Promise<UpdateProfileResponse> {
  const headers = buildAuthHeaders(token);
  return api.put<UpdateProfileResponse>('/users/profile', request, { headers });
}

export async function uploadUserAvatar(
  file: File,
  token?: string
): Promise<UploadAvatarResponse> {
  const headers = buildAuthHeaders(token);
  const formData = new FormData();
  formData.append('file', file);
  return api.upload<UploadAvatarResponse>('/users/avatar', formData, { headers });
}
