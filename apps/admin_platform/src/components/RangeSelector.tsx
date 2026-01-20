import { cn } from '@/lib/utils';

interface RangeOption {
  label: string;
  value: number;
}

interface RangeSelectorProps {
  value: number;
  options: RangeOption[];
  onChange: (value: number) => void;
  label?: string;
}

export default function RangeSelector(props: RangeSelectorProps) {
  return (
    <div className="flex flex-wrap items-center gap-2">
      {props.label ? (
        <span className="text-xs font-medium text-muted-foreground">{props.label}</span>
      ) : null}
      <div className="inline-flex items-center rounded-lg bg-muted p-1 gap-0.5">
        {props.options.map((option) => {
          const isActive = option.value === props.value;
          return (
            <button
              key={option.value}
              type="button"
              onClick={() => props.onChange(option.value)}
              className={cn(
                'inline-flex h-7 items-center justify-center rounded-md px-3',
                'text-xs font-medium transition-all duration-150',
                'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-1',
                isActive
                  ? 'bg-background text-foreground shadow-sm ring-1 ring-black/[0.04] dark:ring-white/[0.06]'
                  : 'text-muted-foreground hover:text-foreground hover:bg-background/50'
              )}
            >
              {option.label}
            </button>
          );
        })}
      </div>
    </div>
  );
}
