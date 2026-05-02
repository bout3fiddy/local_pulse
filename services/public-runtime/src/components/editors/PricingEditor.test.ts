import { describe, expect, it } from 'vitest';
import { editorValueToPricing } from './PricingEditor';

describe('editorValueToPricing', () => {
  it('preserves a numeric zero amount (legitimate $0 price)', () => {
    expect(editorValueToPricing({ amount: 0, currency: 'EUR' })).toEqual({
      free: false,
      amount: 0,
      currency: 'EUR',
      price_unknown: false,
    });
  });

  // Regression: `Number.parseFloat("0") || null` returned `null`,
  // silently discarding a user-typed "0" as "no amount". Must
  // distinguish NaN from parsed-zero.
  it('parses string "0" and "0.00" to numeric 0, not null', () => {
    expect(editorValueToPricing({ amount: '0' }).amount).toBe(0);
    expect(editorValueToPricing({ amount: '0.00' }).amount).toBe(0);
  });

  it('coerces unparseable string amounts to null', () => {
    expect(editorValueToPricing({ amount: '' }).amount).toBeNull();
    expect(editorValueToPricing({ amount: 'abc' }).amount).toBeNull();
  });

  it('passes numeric amounts through unchanged', () => {
    expect(editorValueToPricing({ amount: 15.5, currency: 'USD' })).toEqual({
      free: false,
      amount: 15.5,
      currency: 'USD',
      price_unknown: false,
    });
  });

  it('defaults free to false when absent', () => {
    expect(editorValueToPricing({}).free).toBe(false);
    expect(editorValueToPricing({ free: true }).free).toBe(true);
    expect(editorValueToPricing({ free: false }).free).toBe(false);
  });

  it('preserves explicit null amount (clearing a price)', () => {
    expect(editorValueToPricing({ amount: null }).amount).toBeNull();
  });
});
