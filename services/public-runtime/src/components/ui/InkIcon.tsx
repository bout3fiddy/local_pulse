interface InkIconProps {
  name: 'chevron' | 'sun' | 'moon' | 'ticket';
  class?: string;
}

/** A pen-drawn icon in the colour of the text around it (masks in `_ink.css`). Always decorative. */
export default function InkIcon(props: InkIconProps) {
  return <span class={`ink-icon ink-icon--${props.name} ${props.class ?? ''}`} aria-hidden="true" />;
}
