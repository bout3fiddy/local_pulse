/**
 * REST endpoint paths used by frontend `lib/api/*` callers. Every
 * inline `/foo/bar` literal in those modules should reference an entry
 * here so a backend route rename surfaces as a single contracts edit.
 *
 * Paths are relative to the `/api` base — `clientRequestUtils`
 * prepends that prefix.
 */

export const API_PATHS = {
  users: {
    profile: "/users/profile",
    avatar: "/users/avatar",
    onboardingPrompted: "/users/onboarding/prompted",
  },
  venues: {
    autocomplete: "/venues/autocomplete",
  },
  events: {
    like: (posterId: string) => `/events/${posterId}/like`,
    likesBatch: "/events/likes/batch",
  },
  reviewer: {
    status: "/reviewer/status",
    feedback: "/reviewer/feedback",
  },
} as const;
