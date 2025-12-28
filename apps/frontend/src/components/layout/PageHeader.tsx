import { Show, type JSX } from 'solid-js';

interface PageHeaderProps {
  title: string;
  description?: string;
  class?: string;
}

function PageHeader(props: PageHeaderProps): JSX.Element {
  const classes = () => {
    const base = 'mb-8';
    const custom = props.class ?? '';
    return `${base} ${custom}`.trim();
  };

  return (
    <div class={classes()}>
      <h1 class="text-3xl font-bold text-fg-primary mb-2">
        {props.title}
      </h1>
      <Show when={props.description}>
        <p class="text-fg-secondary">
          {props.description}
        </p>
      </Show>
    </div>
  );
}

export default PageHeader;
