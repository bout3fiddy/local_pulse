export type AnalyticsLevel = 'minimal' | 'full' | 'none';

export interface ConsentPreferences {
  version: number;
  timestamp: string;
  essential: true;
  analytics: AnalyticsLevel;
  location: boolean;
}

export interface ConsentStatusResponse {
  preferences: ConsentPreferences | null;
}

export interface ConsentUpdateRequest {
  analytics: AnalyticsLevel;
  location: boolean;
}
