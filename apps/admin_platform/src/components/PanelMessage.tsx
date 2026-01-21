import type { ReactNode } from 'react';
import { Alert, AlertTitle, AlertDescription } from '@/components/ui/alert';
import { AlertTriangle, AlertCircle, Info } from 'lucide-react';

interface PanelMessageProps {
  title: string;
  message: string;
  tone?: 'info' | 'warn' | 'error';
  action?: ReactNode;
}

const toneToVariant = {
  info: 'default',
  warn: 'warning',
  error: 'destructive',
} as const;

const ToneIcon = {
  info: Info,
  warn: AlertTriangle,
  error: AlertCircle,
} as const;

export default function PanelMessage(props: PanelMessageProps) {
  const tone = props.tone ?? 'info';
  const variant = toneToVariant[tone];
  const Icon = ToneIcon[tone];

  return (
    <Alert variant={variant}>
      <Icon className="h-4 w-4" />
      <AlertTitle>{props.title}</AlertTitle>
      <AlertDescription>
        {props.message}
        {props.action ? <div className="pt-2">{props.action}</div> : null}
      </AlertDescription>
    </Alert>
  );
}
