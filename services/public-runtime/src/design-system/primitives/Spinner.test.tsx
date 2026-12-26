import { render } from '@solidjs/testing-library';
import { describe, expect, it } from 'vitest';
import Spinner from './Spinner';

const duckling = (ui: () => ReturnType<typeof Spinner>) => render(ui).container.firstElementChild as HTMLElement;

describe('Spinner', () => {
  it('is a decorative drawing at the default size', () => {
    const canvas = duckling(() => <Spinner />);
    expect(canvas.tagName).toBe('CANVAS');
    expect(canvas).toHaveAttribute('aria-hidden', 'true');
    expect(canvas.className).toContain('size-10');
    // It bobs; it does not go round.
    expect(canvas.className).not.toContain('animate-spin');
  });

  it('applies sm size classes', () => {
    expect(duckling(() => <Spinner size="sm" />).className).toContain('size-5');
  });

  it('applies custom class alongside defaults', () => {
    const canvas = duckling(() => <Spinner class="my-custom" />);
    expect(canvas.className).toContain('my-custom');
    expect(canvas.className).toContain('size-10');
  });
});
