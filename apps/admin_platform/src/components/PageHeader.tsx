import type { ReactNode } from 'react';

interface PageHeaderProps {
  title: string;
  subtitle?: string;
  actions?: ReactNode;
}

export default function PageHeader(props: PageHeaderProps) {
  return (
    <div className="flex flex-col gap-3 md:flex-row md:items-end md:justify-between">
      <div>
        <h2 className="text-2xl font-bold tracking-tight text-foreground">{props.title}</h2>
        {props.subtitle ? (
          <p className="text-sm text-muted-foreground max-w-2xl">{props.subtitle}</p>
        ) : null}
      </div>
      {props.actions ? (
        <div className="flex flex-wrap items-center gap-3">{props.actions}</div>
      ) : null}
    </div>
  );
}
