import { useMemo } from 'react';

interface HorizontalBarItem {
  label: string;
  value: number;
  /** Optional secondary label shown after the value */
  meta?: string;
}

interface HorizontalBarListProps {
  items: HorizontalBarItem[];
  /** Format function for displaying values */
  formatValue?: (value: number) => string;
  /** Color tone for the bars */
  tone?: 'primary' | 'blue' | 'cyan' | 'green' | 'red';
  /** Maximum number of items to show */
  limit?: number;
}

const toneColors = {
  primary: { track: '#e5e7eb', bar: '#6366f1' },
  blue: { track: '#dbeafe', bar: '#3b82f6' },
  cyan: { track: '#cffafe', bar: '#06b6d4' },
  green: { track: '#dcfce7', bar: '#22c55e' },
  red: { track: '#fee2e2', bar: '#ef4444' },
} as const;

const defaultFormat = (value: number): string => {
  if (value >= 1000000) return `${(value / 1000000).toFixed(1)}M`;
  if (value >= 1000) return `${(value / 1000).toFixed(1)}K`;
  return value.toLocaleString();
};

export default function HorizontalBarList({
  items,
  formatValue = defaultFormat,
  tone = 'primary',
  limit = 5,
}: HorizontalBarListProps) {
  const displayItems = useMemo(() => items.slice(0, limit), [items, limit]);
  const maxValue = useMemo(
    () => Math.max(...displayItems.map((item) => item.value), 1),
    [displayItems]
  );

  if (!displayItems.length) {
    return (
      <div className="text-sm text-muted-foreground py-4">
        No data available.
      </div>
    );
  }

  const colors = toneColors[tone];

  return (
    <div className="space-y-3">
      {displayItems.map((item, index) => {
        const percentage = (item.value / maxValue) * 100;
        return (
          <div key={`${item.label}-${index}`}>
            <div className="flex items-center justify-between gap-3 mb-1.5">
              <span className="text-sm text-foreground truncate flex-1">
                {item.label}
              </span>
              <span className="text-sm font-mono text-foreground tabular-nums shrink-0">
                {formatValue(item.value)}
                {item.meta && (
                  <span className="text-muted-foreground ml-1">{item.meta}</span>
                )}
              </span>
            </div>
            <div
              className="h-2.5 w-full rounded-full overflow-hidden"
              style={{ backgroundColor: colors.track }}
            >
              <div
                className="h-full rounded-full transition-all duration-300"
                style={{
                  width: `${Math.max(percentage, 2)}%`,
                  backgroundColor: colors.bar,
                }}
              />
            </div>
          </div>
        );
      })}
    </div>
  );
}
