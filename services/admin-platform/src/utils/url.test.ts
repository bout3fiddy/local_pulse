import { describe, expect, it } from 'vitest';

import { sanitizeUrl } from './url';

describe('sanitizeUrl', () => {
  it('allows http/https/mailto schemes', () => {
    expect(sanitizeUrl('https://example.com')).toBe('https://example.com');
    expect(sanitizeUrl('http://example.com')).toBe('http://example.com');
    expect(sanitizeUrl('mailto:hello@example.com')).toBe('mailto:hello@example.com');
  });

  it('trims whitespace and rejects dangerous schemes', () => {
    expect(sanitizeUrl(' javascript:alert(1)')).toBeNull();
    expect(sanitizeUrl('DATA:text/html;base64,abcd')).toBeNull();
    expect(sanitizeUrl('vbscript:alert(1)')).toBeNull();
    expect(sanitizeUrl('file:///etc/passwd')).toBeNull();
    expect(sanitizeUrl('blob:https://example.com/abc')).toBeNull();
  });

  it('rejects encoded javascript scheme', () => {
    expect(sanitizeUrl('java%0ascript:alert(1)')).toBeNull();
  });

  it('allows relative and protocol-relative URLs', () => {
    expect(sanitizeUrl('/events/123')).toBe('/events/123');
    expect(sanitizeUrl('//example.com/path')).toBe('//example.com/path');
  });

  it('returns null for empty values', () => {
    expect(sanitizeUrl('')).toBeNull();
    expect(sanitizeUrl('   ')).toBeNull();
  });
});
