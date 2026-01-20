import type { ElementType } from 'react';
import { AlertTriangle, AlertCircle, Info, XCircle } from 'lucide-react';
import { Badge } from '@/components/ui/badge';
import { cn } from '@/lib/utils';
import type { SentryIssueLevel } from '@/lib/analytics';

export const LEVEL_CONFIG: Record<
  SentryIssueLevel,
  { label: string; className: string; icon: ElementType }
> = {
  fatal: { label: 'Fatal', className: 'bg-red-600 text-white hover:bg-red-700', icon: XCircle },
  error: { label: 'Error', className: 'bg-orange-500 text-white hover:bg-orange-600', icon: AlertCircle },
  warning: { label: 'Warning', className: 'bg-yellow-500 text-black hover:bg-yellow-600', icon: AlertTriangle },
  info: { label: 'Info', className: 'bg-blue-500 text-white hover:bg-blue-600', icon: Info },
};

export function LevelBadge({ level }: { level: SentryIssueLevel | null | undefined }) {
  if (!level || !LEVEL_CONFIG[level]) {
    return <Badge variant="secondary" className="text-[11px]">Unknown</Badge>;
  }
  const config = LEVEL_CONFIG[level];
  const Icon = config.icon;
  return (
    <Badge className={cn('text-[11px] gap-1', config.className)}>
      <Icon className="h-3 w-3" />
      {config.label}
    </Badge>
  );
}

export function PlatformBadge({ platform }: { platform: string | null | undefined }) {
  if (!platform) return null;
  const platformLabels: Record<string, string> = {
    python: 'Python',
    javascript: 'JavaScript',
    node: 'Node.js',
    typescript: 'TypeScript',
    java: 'Java',
    go: 'Go',
    ruby: 'Ruby',
    php: 'PHP',
    csharp: 'C#',
    swift: 'Swift',
    kotlin: 'Kotlin',
  };
  return (
    <Badge variant="default" className="text-[10px] font-mono">
      {platformLabels[platform] || platform}
    </Badge>
  );
}
