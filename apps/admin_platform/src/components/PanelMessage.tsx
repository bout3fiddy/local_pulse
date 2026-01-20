import type { ReactNode } from 'react';
import { cn } from '@/lib/utils';

interface PanelMessageProps {
  title: string;
  message: string;
  tone?: 'info' | 'warn' | 'error';
  action?: ReactNode;
}

const toneConfig = {
  info: {
    container: 'bg-muted/50 dark:bg-muted/30',
    icon: 'text-muted-foreground',
    title: 'text-foreground',
    message: 'text-muted-foreground',
  },
  warn: {
    container: 'bg-amber-500/10 dark:bg-amber-500/15',
    icon: 'text-amber-600 dark:text-amber-500',
    title: 'text-amber-900 dark:text-amber-200',
    message: 'text-amber-800/80 dark:text-amber-300/80',
  },
  error: {
    container: 'bg-red-500/10 dark:bg-red-500/15',
    icon: 'text-red-600 dark:text-red-500',
    title: 'text-red-900 dark:text-red-200',
    message: 'text-red-800/80 dark:text-red-300/80',
  },
} as const;

export default function PanelMessage(props: PanelMessageProps) {
  const tone = props.tone ?? 'info';
  const config = toneConfig[tone];

  return (
    <div
      className={cn(
        'rounded-xl p-4 flex items-start gap-3',
        config.container
      )}
    >
      <div className={cn('mt-0.5', config.icon)}>
        {tone === 'warn' ? (
          <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" />
          </svg>
        ) : tone === 'error' ? (
          <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
          </svg>
        ) : (
          <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
          </svg>
        )}
      </div>
      <div className="flex-1 min-w-0">
        <div className={cn('text-sm font-medium', config.title)}>{props.title}</div>
        <div className={cn('text-sm mt-0.5', config.message)}>{props.message}</div>
        {props.action ? <div className="pt-2">{props.action}</div> : null}
      </div>
    </div>
  );
}
