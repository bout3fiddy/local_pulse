/**
 * Onboarding prompt — `POST /api/users/onboarding/prompted` response.
 */
import { z } from "zod";

export const OnboardingPromptResponseSchema = z.object({
  onboarding_prompted_at: z.string().nullable(),
});

export type OnboardingPromptResponse = z.infer<typeof OnboardingPromptResponseSchema>;

/** Alias kept for symmetry with the file name. */
export const OnboardingSchema = OnboardingPromptResponseSchema;
