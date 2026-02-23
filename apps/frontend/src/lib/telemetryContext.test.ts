import { afterEach, describe, expect, it } from 'vitest';
import { buildFullTelemetryContext, resolveTelemetryRoute } from './telemetryContext';

function setViewportWidth(width: number): void {
  Object.defineProperty(window, 'innerWidth', {
    configurable: true,
    value: width,
  });
}

describe('resolveTelemetryRoute', () => {
  afterEach(() => {
    window.history.replaceState({}, '', '/');
  });

  it('prefers explicit route overrides and preserves empty-string overrides', () => {
    expect(resolveTelemetryRoute('/explicit-route')).toBe('/explicit-route');
    expect(resolveTelemetryRoute('')).toBe('');
  });

  it('falls back to pathname and hash when no route override is provided', () => {
    window.history.replaceState({}, '', '/events?utm_source=test#details');
    expect(resolveTelemetryRoute()).toBe('/events#details');
    expect(resolveTelemetryRoute(null)).toBe('/events#details');
  });
});

describe('buildFullTelemetryContext', () => {
  afterEach(() => {
    window.history.replaceState({}, '', '/');
  });

  it('extracts UTM parameters with null defaults for missing keys', () => {
    window.history.replaceState(
      {},
      '',
      '/events?utm_source=instagram&utm_campaign=spring-launch'
    );

    const context = buildFullTelemetryContext();

    expect(context.utmParams).toEqual({
      utm_source: 'instagram',
      utm_medium: null,
      utm_campaign: 'spring-launch',
      utm_term: null,
      utm_content: null,
    });
  });

  it('derives device type from viewport width', () => {
    setViewportWidth(375);
    expect(buildFullTelemetryContext().deviceType).toBe('mobile');

    setViewportWidth(1280);
    expect(buildFullTelemetryContext().deviceType).toBe('desktop');
  });
});
