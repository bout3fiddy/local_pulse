import type { JSX } from 'solid-js';
import { render } from '@solidjs/testing-library';
import { describe, expect, it } from 'vitest';
import * as Icons from './index';

type IconComponent = (props: { class?: string; 'data-testid'?: string }) => JSX.Element;

describe('icons', () => {
  it('renders each exported icon', () => {
    const entries = Object.entries(Icons).filter(([, value]) => typeof value === 'function');

    const { container } = render(() => (
      <div>
        {entries.map(([name, Icon]) => {
          const Component = Icon as IconComponent;
          return <Component class="test-icon" data-testid={name} />;
        })}
      </div>
    ));

    expect(container.querySelectorAll('svg').length).toBe(entries.length);
  });
});
