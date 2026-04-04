import { api } from './client';
import { requireAuthHeaders } from './session';

export interface ReviewerStatusResponse {
  is_reviewer: boolean;
}

export interface BreadcrumbEntry {
  t: number;
  type: 'click' | 'navigate' | 'scroll';
  url?: string;
  selector?: string;
  text?: string;
  y?: number;
}

export interface ReviewerFeedbackPayload {
  page_url: string;
  element_selector: string | null;
  element_tag: string | null;
  element_text: string | null;
  click_x: number;
  click_y: number;
  viewport_width: number;
  viewport_height: number;
  comment: string;
  breadcrumbs?: BreadcrumbEntry[];
  // Browser diagnostics
  user_agent?: string;
  screen_width?: number;
  screen_height?: number;
  device_pixel_ratio?: number;
}

export interface ReviewerFeedbackResponse {
  id: string;
  created_at: string;
}

export async function fetchReviewerStatus(): Promise<ReviewerStatusResponse> {
  return api.get<ReviewerStatusResponse>('/reviewer/status', {
    headers: requireAuthHeaders(),
  });
}

export async function submitReviewerFeedback(
  payload: ReviewerFeedbackPayload,
): Promise<ReviewerFeedbackResponse> {
  return api.post<ReviewerFeedbackResponse>('/reviewer/feedback', payload, {
    headers: requireAuthHeaders(),
  });
}
