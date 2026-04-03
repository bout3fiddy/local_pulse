import { describe, expect, it } from 'vitest';
import { Footer, Header, Layout } from './index';

describe('layout index exports', () => {
  it('exposes layout components', () => {
    expect(typeof Layout).toBe('function');
    expect(typeof Header).toBe('function');
    expect(typeof Footer).toBe('function');
  });
});
