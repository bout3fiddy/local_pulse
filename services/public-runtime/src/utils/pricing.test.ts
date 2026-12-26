import { describe, expect, it } from 'vitest';
import { formatPricingLabel, formatPricingPayload } from './pricing';

describe('formatPricingLabel', () => {
  it('returns null for missing or non-object payloads', () => {
    expect(formatPricingLabel(null)).toBeNull();
    expect(formatPricingLabel(undefined)).toBeNull();
    expect(formatPricingLabel({})).toBeNull();
  });

  it('emits "Free" when the payload is flagged free', () => {
    expect(formatPricingLabel({ free: true })).toBe('Free');
  });

  it('prepends "From" to a single currency-symbol price', () => {
    expect(formatPricingLabel({ amount: 15, currency: 'EUR' })).toBe('From €15');
  });

  it('prepends "From" to an ISO-code price such as CHF 15', () => {
    expect(formatPricingLabel({ amount: 15, currency: 'CHF' })).toBe('From CHF 15');
  });

  it('passes ranges through unchanged (no "From" prefix)', () => {
    expect(formatPricingLabel({ min: 10, max: 20, currency: 'EUR' })).toBe(
      '€10 - €20',
    );
  });

  it('passes prose details through verbatim', () => {
    expect(formatPricingLabel({ details: 'U-pas tickets: €5' })).toBe(
      'U-pas tickets: €5',
    );
  });
});

describe('formatPricingPayload (sanity)', () => {
  it('formats free as the FREE sentinel consumed by formatPricingLabel', () => {
    expect(formatPricingPayload({ free: true })).toBe('FREE');
  });

  it('formats a numeric amount with the currency symbol', () => {
    expect(formatPricingPayload({ amount: 15, currency: 'EUR' })).toBe('€15');
  });

  it('shows both decimals for amounts with cents', () => {
    expect(formatPricingPayload({ amount: 18.5, currency: 'EUR' })).toBe('€18.50');
    expect(formatPricingPayload({ min: 7.5, max: 10, currency: 'EUR' })).toBe('€7.50 - €10');
  });
});
