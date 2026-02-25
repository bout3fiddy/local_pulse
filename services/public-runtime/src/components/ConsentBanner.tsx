import { Show } from 'solid-js';
import { Button } from '@/components/ui';

interface ConsentBannerProps {
  open: boolean;
  onEnableRicher: () => void;
  onOptOut: () => void;
}

function ConsentBanner(props: ConsentBannerProps) {
  return (
    <Show when={props.open}>
      <div class="consent-banner" role="region" aria-label="Analytics consent">
        <div class="consent-banner__content">
          <p class="consent-banner__copy">
            No third-party tracking. We collect minimal, non-identifying analytics to improve your experience.
          </p>
          <div class="consent-banner__actions">
            <Button size="sm" variant="secondary" onClick={props.onOptOut}>
              Decline
            </Button>
            <Button size="sm" onClick={props.onEnableRicher}>
              Accept
            </Button>
          </div>
        </div>
      </div>
    </Show>
  );
}

export default ConsentBanner;
