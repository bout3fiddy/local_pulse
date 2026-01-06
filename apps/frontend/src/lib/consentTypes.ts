export type AnalyticsLevel = 'minimal' | 'full' | 'none';

export interface ConsentPreferences {
  version: number;
  timestamp: string;
  essential: true;
  analytics: AnalyticsLevel;
}

export interface ConsentStatusResponse {
  preferences: ConsentPreferences | null;
}

export interface ConsentUpdateRequest {
  analytics: AnalyticsLevel;
}
