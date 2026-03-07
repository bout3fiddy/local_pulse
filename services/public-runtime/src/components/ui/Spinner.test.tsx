import { render } from '@solidjs/testing-library';
import { describe, expect, it } from 'vitest';
import Spinner from './Spinner';

describe('Spinner', () => {
  it('applies default md size classes', () => {
    const { container } = render(() => <Spinner />);
    const div = container.firstElementChild as HTMLElement;
    expect(div.className).toContain('size-8');
    expect(div.className).toContain('border-2');
    expect(div.className).toContain('animate-spin');
  });

  it('applies sm size classes', () => {
    const { container } = render(() => <Spinner size="sm" />);
    const div = container.firstElementChild as HTMLElement;
    expect(div.className).toContain('size-4');
  });

  it('applies custom class alongside defaults', () => {
    const { container } = render(() => <Spinner class="my-custom" />);
    const div = container.firstElementChild as HTMLElement;
    expect(div.className).toContain('my-custom');
    expect(div.className).toContain('animate-spin');
  });
});
