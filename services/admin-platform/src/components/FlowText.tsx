import { useMemo } from 'react';
import ArrowRight from './icons/ArrowRight';

interface FlowTextProps {
  /** Text containing "->" separators to be replaced by arrow icons */
  text: string;
  /** CSS class for the container */
  className?: string;
  /** CSS class for arrow icons */
  arrowClass?: string;
}

/**
 * Renders text with "->" replaced by SVG arrow icons.
 * Example: "Search -> View -> Like" becomes "Search → View → Like" with proper icons
 */
export default function FlowText(props: FlowTextProps) {
  const segments = useMemo(() => props.text.split(/\s*->\s*/), [props.text]);

  return (
    <span className={`inline-flex items-center gap-1.5 ${props.className ?? ''}`.trim()}>
      {segments.map((segment, index) => (
        <span key={`${segment}-${index}`} className="inline-flex items-center gap-1.5">
          <span>{segment}</span>
          {index < segments.length - 1 ? (
            <ArrowRight className={props.arrowClass ?? 'size-3.5 text-fg-tertiary flex-shrink-0'} />
          ) : null}
        </span>
      ))}
    </span>
  );
}
