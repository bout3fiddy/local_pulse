import FlowText from './FlowText';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';

interface FunnelStep {
  label: string;
  value: number;
  rate?: string;
}

interface FunnelCardProps {
  title: string;
  description?: string;
  steps: FunnelStep[];
}

export default function FunnelCard(props: FunnelCardProps) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>
          <FlowText text={props.title} arrowClass="size-4 text-muted-foreground" />
        </CardTitle>
        {props.description ? (
          <CardDescription>{props.description}</CardDescription>
        ) : null}
      </CardHeader>
      <CardContent className="flex flex-col">
        {props.steps.map((step, index) => (
          <div
            className="flex items-center justify-between py-2.5 border-t border-border/50 first:border-t-0"
            key={`${step.label}-${index}`}
          >
            <span className="text-sm text-foreground flex items-center gap-2">
              {step.label}
              {step.rate ? (
                <span className="text-xs text-muted-foreground">{step.rate}</span>
              ) : null}
            </span>
            <span className="font-mono text-base font-medium text-foreground tabular-nums">
              {step.value.toLocaleString()}
            </span>
          </div>
        ))}
      </CardContent>
    </Card>
  );
}
