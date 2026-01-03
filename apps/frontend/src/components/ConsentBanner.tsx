import { Show } from 'solid-js';
import { Button } from '@/components/ui';

interface ConsentBannerProps {
  open: boolean;
  onKeepMinimal: () => void;
  onEnableRicher: () => void;
  onOptOut: () => void;
  onDismiss: () => void;
}

function ConsentBanner(props: ConsentBannerProps) {
  return (
    <Show when={props.open}>
      <div class="consent-banner" role="region" aria-label="Privacy-first analytics">
        <button
          type="button"
          class="consent-banner__dismiss"
          aria-label="Dismiss analytics banner"
          onClick={props.onDismiss}
        >
          x
        </button>

        <div class="consent-banner__content">
          <div class="consent-banner__copy">
            <p class="consent-banner__title">Privacy-first analytics</p>
            <p class="consent-banner__description">
              We collect minimal anonymous usage to improve your experience. You can opt out
              or enable richer analytics at any time.
            </p>
          </div>

          <div class="consent-banner__actions">
            <Button size="sm" onClick={props.onKeepMinimal}>
              Keep minimal analytics
            </Button>
            <Button size="sm" variant="ghost" onClick={props.onEnableRicher}>
              Enable richer analytics
            </Button>
            <Button size="sm" variant="text" onClick={props.onOptOut}>
              Opt out
            </Button>
          </div>
        </div>
      </div>
    </Show>
  );
}

export default ConsentBanner;
