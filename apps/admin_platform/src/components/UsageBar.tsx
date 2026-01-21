import { cn } from '@/lib/utils';

interface UsageBarProps {
  label: string;
  valueLabel: string;
  limitLabel?: string;
  percent?: number | null;
  tone?: 'default' | 'warn' | 'critical';
}

const toneClasses = {
  default: 'bg-foreground',
  warn: 'bg-amber-500',
  critical: 'bg-red-500',
} as const;

export default function UsageBar({
  label,
  valueLabel,
  limitLabel,
  percent,
  tone = 'default',
}: UsageBarProps) {
  const normalized =
    percent === null || percent === undefined
      ? null
      : Math.min(1, Math.max(0, percent));

  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between gap-3 text-xs text-muted-foreground">
        <span className="font-medium text-foreground">{label}</span>
        <span className="font-mono text-foreground">
          {valueLabel}
          {limitLabel ? <span className="text-muted-foreground"> / {limitLabel}</span> : null}
        </span>
      </div>
      <div className="h-2.5 w-full rounded-full bg-muted/70 overflow-hidden">
        <div
          className={cn(
            'h-full rounded-full transition-all duration-300',
            normalized === null ? 'bg-muted-foreground/40' : toneClasses[tone]
          )}
          style={{ width: `${normalized === null ? 100 : Math.max(normalized * 100, 2)}%` }}
        />
      </div>
      {normalized === null ? (
        <div className="text-[11px] text-muted-foreground">
          No limit configured
        </div>
      ) : null}
    </div>
  );
}
