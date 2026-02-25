import { cn } from '@/lib/utils';

interface InfoSectionProps {
  title?: string;
  children: React.ReactNode;
  className?: string;
}

/**
 * A subtle info section for explaining metrics and data.
 * Use this to provide context before a group of metrics or charts.
 */
export default function InfoSection({ title, children, className }: InfoSectionProps) {
  return (
    <div
      className={cn(
        'rounded-lg border border-border/50 bg-muted/30 px-4 py-3',
        className
      )}
    >
      {title ? (
        <div className="text-xs font-medium text-muted-foreground uppercase tracking-wide mb-1">
          {title}
        </div>
      ) : null}
      <p className="text-sm text-muted-foreground leading-relaxed">{children}</p>
    </div>
  );
}
