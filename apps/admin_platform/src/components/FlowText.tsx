import { For, Show } from 'solid-js';
import ArrowRight from './icons/ArrowRight';

interface FlowTextProps {
  /** Text containing "->" separators to be replaced with arrow icons */
  text: string;
  /** CSS class for the container */
  class?: string;
  /** CSS class for arrow icons */
  arrowClass?: string;
}

/**
 * Renders text with "->" replaced by SVG arrow icons.
 * Example: "Search -> View -> Like" becomes "Search → View → Like" with proper icons
 */
export default function FlowText(props: FlowTextProps) {
  const segments = () => props.text.split(/\s*->\s*/);

  return (
    <span class={`inline-flex items-center gap-1.5 ${props.class ?? ''}`}>
      <For each={segments()}>
        {(segment, index) => (
          <>
            <span>{segment}</span>
            <Show when={index() < segments().length - 1}>
              <ArrowRight class={props.arrowClass ?? 'size-3.5 text-fg-tertiary flex-shrink-0'} />
            </Show>
          </>
        )}
      </For>
    </span>
  );
}
