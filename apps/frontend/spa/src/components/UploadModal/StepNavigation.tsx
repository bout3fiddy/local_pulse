import { Show, type JSX } from 'solid-js';
import { Button } from '@/components/ui';

interface StepNavigationProps {
  onBack?: () => void;
  onNext?: () => void;
  nextLabel?: string;
  backLabel?: string;
  nextDisabled?: boolean;
  nextLoading?: boolean;
  showBack?: boolean;
  extraButtons?: JSX.Element;
  class?: string;
}

function StepNavigation(props: StepNavigationProps): JSX.Element {
  const showBack = () => props.showBack ?? true;
  const backLabel = () => props.backLabel ?? 'Back';
  const nextLabel = () => props.nextLabel ?? 'Next';

  const classes = () => {
    const base = 'mt-6 flex justify-between gap-3';
    const custom = props.class ?? '';
    return `${base} ${custom}`.trim();
  };

  return (
    <div class={classes()}>
      <Show when={showBack() && props.onBack} fallback={<div />}>
        <Button variant="secondary" onClick={props.onBack}>
          {backLabel()}
        </Button>
      </Show>

      <div class="flex gap-3">
        {props.extraButtons}
        <Show when={props.onNext}>
          <Button 
            variant="primary" 
            onClick={props.onNext} 
            disabled={props.nextDisabled}
            loading={props.nextLoading}
          >
            {nextLabel()}
          </Button>
        </Show>
      </div>
    </div>
  );
}

export default StepNavigation;
