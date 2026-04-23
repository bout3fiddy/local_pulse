import {
  API_PATHS,
  type BreadcrumbEntry,
  type ReviewerFeedbackResponse,
  type ReviewerStatus,
} from '@localpulse/api-contracts';
import { api } from './client';
import { requireAuthHeaders } from './session';

// Re-exported for `components/ReviewerOverlay.tsx`, which builds its
// own breadcrumb buffer from this shape.
export type { BreadcrumbEntry };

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

export async function fetchReviewerStatus(): Promise<ReviewerStatus> {
  return api.get<ReviewerStatus>(API_PATHS.reviewer.status, {
    headers: requireAuthHeaders(),
  });
}

export async function submitReviewerFeedback(
  payload: ReviewerFeedbackPayload,
): Promise<ReviewerFeedbackResponse> {
  return api.post<ReviewerFeedbackResponse>(API_PATHS.reviewer.feedback, payload, {
    headers: requireAuthHeaders(),
  });
}
