import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';

vi.mock('recharts', async () => {
  const React = await import('react');
  return {
    ResponsiveContainer: ({ children }: { children?: React.ReactNode }) => (
      <div data-testid="responsive">{children}</div>
    ),
    Tooltip: () => null,
    Legend: () => null,
  };
});

import { ChartContainer } from './chart';

describe('ChartContainer', () => {
  it('renders chart colors as inline CSS variables (no inline <style> tags)', () => {
    const html = renderToStaticMarkup(
      <ChartContainer config={{ value: { color: 'hsl(217 91% 60%)' } }}>
        <div />
      </ChartContainer>
    );

    expect(html).toContain('--color-value:hsl(217 91% 60%)');
    expect(html).not.toContain('<style');
  });
});
