import { describe, expect, it } from 'vitest';
import { MODAL_SURFACE_BASE_CLASS } from './modalPrimitives';

describe('modalPrimitives', () => {
  it('uses rounded modal surfaces by default', () => {
    expect(MODAL_SURFACE_BASE_CLASS).toContain('rounded');
    expect(MODAL_SURFACE_BASE_CLASS).not.toContain('rounded-lg');
  });
});
