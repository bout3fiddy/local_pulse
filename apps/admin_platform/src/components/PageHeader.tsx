import type { ReactNode } from 'react';

interface PageHeaderProps {
  title: string;
  subtitle?: string;
  actions?: ReactNode;
}

export default function PageHeader(props: PageHeaderProps) {
  return (
    <div className="flex flex-col gap-3 md:flex-row md:items-end md:justify-between min-w-0">
      <div className="min-w-0 flex-1">
        <h2 className="text-xl sm:text-2xl font-bold tracking-tight text-foreground">{props.title}</h2>
        {props.subtitle ? (
          <p className="text-xs sm:text-sm text-muted-foreground max-w-2xl">{props.subtitle}</p>
        ) : null}
      </div>
      {props.actions ? (
        <div className="flex flex-wrap items-center gap-2 sm:gap-3 shrink-0">{props.actions}</div>
      ) : null}
    </div>
  );
}
