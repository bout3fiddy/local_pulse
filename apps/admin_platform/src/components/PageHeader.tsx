import type { JSX } from 'solid-js';

interface PageHeaderProps {
  title: string;
  subtitle?: string;
  actions?: JSX.Element;
}

export default function PageHeader(props: PageHeaderProps) {
  return (
    <div class="page-header">
      <div>
        <h2 class="page-title">{props.title}</h2>
        {props.subtitle && <p class="page-subtitle">{props.subtitle}</p>}
      </div>
      {props.actions && <div class="page-actions">{props.actions}</div>}
    </div>
  );
}
