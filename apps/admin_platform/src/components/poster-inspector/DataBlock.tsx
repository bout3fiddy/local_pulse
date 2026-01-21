/**
 * Simple text block with label for displaying key-value data.
 */

interface DataBlockProps {
  label: string;
  value: string | null | undefined;
  prefix?: string;
}

export function DataBlock({ label, value, prefix = '' }: DataBlockProps) {
  const displayValue = value ? `${prefix}${value}` : 'Not provided';
  const isEmpty = !value;

  return (
    <div>
      <p className="text-xs font-medium text-muted-foreground mb-2">{label}</p>
      <div className="bg-muted/40 rounded-lg p-3 border border-border/30">
        <p className={`text-sm whitespace-pre-wrap ${isEmpty ? 'text-muted-foreground' : ''}`}>
          {displayValue}
        </p>
      </div>
    </div>
  );
}
