import { For } from 'solid-js';
import FlowText from './FlowText';

interface FunnelStep {
  label: string;
  value: number;
  rate?: string;
}

interface FunnelCardProps {
  title: string;
  steps: FunnelStep[];
}

export default function FunnelCard(props: FunnelCardProps) {
  return (
    <div class="panel-card">
      <div class="panel-header">
        <h3 class="panel-title">
          <FlowText text={props.title} arrowClass="size-4 text-accent-cyan" />
        </h3>
      </div>
      <div class="flex flex-col gap-1">
        <For each={props.steps}>
          {(step) => (
            <div class="funnel-row">
              <span class="funnel-step">
                {step.label}
                {step.rate && <span class="funnel-rate">{step.rate}</span>}
              </span>
              <span class="funnel-value">{step.value}</span>
            </div>
          )}
        </For>
      </div>
    </div>
  );
}
