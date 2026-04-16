import { render } from '@solidjs/testing-library';
import { describe, expect, it } from 'vitest';
import Skeleton from './Skeleton';

describe('Skeleton', () => {
  it('applies default width/height/rounded classes', () => {
    const { container } = render(() => <Skeleton />);
    const div = container.firstElementChild as HTMLElement;
    expect(div.className).toContain('w-full');
    expect(div.className).toContain('h-4');
    expect(div.className).toContain('rounded');
    expect(div.className).toContain('animate-pulse');
  });

  it('applies custom width and height', () => {
    const { container } = render(() => <Skeleton width="w-32" height="h-8" />);
    const div = container.firstElementChild as HTMLElement;
    expect(div.className).toContain('w-32');
    expect(div.className).toContain('h-8');
  });

  it('applies rounded-full variant', () => {
    const { container } = render(() => <Skeleton rounded="full" />);
    const div = container.firstElementChild as HTMLElement;
    expect(div.className).toContain('rounded-full');
  });

  it('applies custom class alongside defaults', () => {
    const { container } = render(() => <Skeleton class="mt-4" />);
    const div = container.firstElementChild as HTMLElement;
    expect(div.className).toContain('mt-4');
    expect(div.className).toContain('animate-pulse');
  });
});
