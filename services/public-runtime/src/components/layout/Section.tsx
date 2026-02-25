import type { JSX } from 'solid-js';

interface SectionProps {
  children: JSX.Element;
  class?: string;
}

function Section(props: SectionProps): JSX.Element {
  const classes = () => {
    const base = 'bg-bg-secondary border border-border p-6';
    const custom = props.class ?? '';
    return `${base} ${custom}`.trim();
  };

  return <section class={classes()}>{props.children}</section>;
}

export default Section;
