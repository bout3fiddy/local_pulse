/**
 * Poster Inspector API client functions.
 */

import { apiGet } from '@/lib/api';
import { getAccessToken } from '@/stores/adminAuth';

// Types

export interface PosterListItem {
  poster_id: string;
  user_email: string | null;
  status: string | null;
  vision_status: string | null;
  created_at: string | null;
  image_url: string | null;
}

export interface PosterListResponse {
  items: PosterListItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface PosterUserInputs {
  user_email: string | null;
  uploaded_at: string | null;
  draft_status: string | null;
  location_hint: string | null;
  extra_context: string | null;
  urls: string[];
  ticket_url: string | null;
  metadata: Record<string, unknown>;
  error_message: string | null;
}

export interface PosterContextDocument {
  vision_model: string | null;
  is_safe: boolean | null;
  rejection_reason: string | null;
  overall_theme: string | null;
  visual_style: string | null;
  target_audience: string | null;
  atmosphere: string | null;
  event_type: string | null;
  notable_clues: string[];
  atmosphere_tags: string[];
  audience_tags: string[];
  poster_text: string | null;
  text_hash: string | null;
  context_document_text: string | null;
  vision_result_raw: Record<string, unknown> | null;
  extracted_events: Record<string, unknown>[];
  extracted_entities: Record<string, unknown>[];
}

export interface PosterCompiledOutput {
  compiled_at: string | null;
  compiled_pulse_script: string | null;
  search_blob: Record<string, unknown> | null;
  enrichment_providers: string[];
  venue_data: Record<string, unknown> | null;
  cost_summary: Record<string, unknown> | null;
  extracted_text: string | null;
  word_count: number | null;
  ocr_confidence: number | null;
}

export interface PosterDetailResponse {
  poster_id: string;
  created_at: string | null;
  status: string | null;
  vision_status: string | null;
  image_url: string | null;
  user_inputs: PosterUserInputs | null;
  context_document: PosterContextDocument | null;
  compiled_output: PosterCompiledOutput | null;
}

export interface FetchPostersParams {
  page?: number;
  page_size?: number;
  status?: string | null;
  search?: string | null;
  sort_by?: string;
  sort_order?: 'asc' | 'desc';
}

// API Functions

export async function fetchPosters(params: FetchPostersParams = {}): Promise<PosterListResponse> {
  const token = getAccessToken();
  const searchParams = new URLSearchParams();

  if (params.page) searchParams.set('page', String(params.page));
  if (params.page_size) searchParams.set('page_size', String(params.page_size));
  if (params.status && params.status !== 'all') searchParams.set('status', params.status);
  if (params.search) searchParams.set('search', params.search);
  if (params.sort_by) searchParams.set('sort_by', params.sort_by);
  if (params.sort_order) searchParams.set('sort_order', params.sort_order);

  const queryString = searchParams.toString();
  const url = `/api/admin/posters${queryString ? `?${queryString}` : ''}`;

  return apiGet<PosterListResponse>(url, token);
}

export async function fetchPosterDetail(posterId: string): Promise<PosterDetailResponse> {
  const token = getAccessToken();
  return apiGet<PosterDetailResponse>(`/api/admin/posters/${posterId}`, token);
}
