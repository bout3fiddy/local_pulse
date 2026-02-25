import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';
import FlowText from './FlowText';
import { Badge } from '@/components/ui/badge';
import { cn } from '@/lib/utils';

interface MetricCardProps {
  label: string;
  value: string | number;
  meta?: string;
  badge?: { label: string; tone: 'success' | 'warning' | 'info' };
  tone?: 'primary' | 'blue' | 'cyan' | 'green' | 'red';
  linkTo?: string;
  children?: ReactNode;
}

const hasArrow = (text: string) => text.includes('->');

export default function MetricCard(props: MetricCardProps) {
  const baseClasses = cn(
    'rounded-xl bg-card p-4 transition-all duration-200',
    'ring-1 ring-black/[0.04] dark:ring-white/[0.06]',
    'shadow-sm dark:shadow-none',
    'hover:ring-black/[0.08] dark:hover:ring-white/[0.12]',
    'hover:shadow-md dark:hover:shadow-none',
    props.linkTo && 'cursor-pointer'
  );

  const cardContent = (
    <>
      <div className="flex items-center justify-between">
        <span className="text-xs font-medium text-muted-foreground">
          {hasArrow(props.label) ? (
            <FlowText text={props.label} arrowClass="size-3 text-muted-foreground" />
          ) : (
            props.label
          )}
        </span>
        {props.badge ? <Badge variant={props.badge.tone}>{props.badge.label}</Badge> : null}
      </div>
      <div className="mt-2 text-2xl font-semibold font-mono text-foreground">{props.value}</div>
      {props.meta ? (
        <div className="mt-1 text-xs text-muted-foreground truncate">
          {hasArrow(props.meta) ? (
            <FlowText text={props.meta} arrowClass="size-2.5 text-muted-foreground/50" />
          ) : (
            props.meta
          )}
        </div>
      ) : null}
      {props.children}
    </>
  );

  if (props.linkTo) {
    return (
      <Link to={props.linkTo} className={cn(baseClasses, 'block no-underline')}>
        {cardContent}
      </Link>
    );
  }

  return <div className={baseClasses}>{cardContent}</div>;
}
