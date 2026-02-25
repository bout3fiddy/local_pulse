import { Skeleton } from '@/components/ui/skeleton';
import { Card } from '@/components/ui/card';

interface LoadingBlockProps {
  label?: string;
  variant?: 'inline' | 'skeleton' | 'chart' | 'metrics';
}

function MetricCardSkeleton() {
  return (
    <div className="rounded-xl bg-card p-4 ring-1 ring-black/[0.04] dark:ring-white/[0.06] shadow-sm dark:shadow-none">
      <Skeleton className="h-3 w-20 mb-3" />
      <Skeleton className="h-7 w-16 mb-2" />
      <Skeleton className="h-3 w-24" />
    </div>
  );
}

export default function LoadingBlock(props: LoadingBlockProps) {
  const variant = props.variant ?? 'skeleton';

  if (variant === 'inline') {
    return (
      <Card className="flex items-center gap-3 text-sm text-muted-foreground">
        <div className="h-2 w-2 rounded-full bg-primary/40 animate-pulse" />
        <span>{props.label ?? 'Loading...'}</span>
      </Card>
    );
  }

  if (variant === 'chart') {
    return (
      <Card>
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <Skeleton className="h-4 w-32" />
            <Skeleton className="h-3 w-20" />
          </div>
          <Skeleton className="h-40 sm:h-52 rounded-lg" />
        </div>
      </Card>
    );
  }

  if (variant === 'metrics') {
    return (
      <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 gap-4">
        {Array.from({ length: 5 }).map((_, i) => (
          <MetricCardSkeleton key={i} />
        ))}
      </div>
    );
  }

  return (
    <Card>
      <div className="space-y-4">
        <Skeleton className="h-4 w-1/4" />
        <Skeleton className="h-8 w-1/3" />
        <Skeleton className="h-3 w-1/2" />
      </div>
    </Card>
  );
}

export { MetricCardSkeleton };
