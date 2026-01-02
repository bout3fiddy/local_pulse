import { createEffect, createSignal } from 'solid-js';
import { BaseModal, Button } from '@/components/ui';
import type { ConsentPreferences } from '@/lib/consent';

const CONSENT_COPY =
  'We use cookies and location to show nearby events, improve search quality, and keep the experience fast. You can continue without enabling location.';

interface ConsentModalProps {
  open: boolean;
  preferences: ConsentPreferences;
  onOpenChange: (open: boolean) => void;
  onSave: (preferences: ConsentPreferences) => void;
  onAcceptAll: () => void;
  onReject: () => void;
}

function ConsentModal(props: ConsentModalProps) {
  const [analyticsEnabled, setAnalyticsEnabled] = createSignal(props.preferences.analytics);
  const [locationEnabled, setLocationEnabled] = createSignal(props.preferences.location);

  createEffect(() => {
    if (props.open) {
      setAnalyticsEnabled(props.preferences.analytics);
      setLocationEnabled(props.preferences.location);
    }
  });

  const handleSave = () => {
    props.onSave({
      ...props.preferences,
      analytics: analyticsEnabled(),
      location: locationEnabled(),
    });
  };

  return (
    <BaseModal
      open={props.open}
      onOpenChange={props.onOpenChange}
      title="Privacy preferences"
      description={CONSENT_COPY}
      size="md"
      scrollable
      footer={(
        <div class="consent-actions">
          <Button variant="ghost" onClick={props.onReject}>Reject non-essential</Button>
          <Button variant="secondary" onClick={handleSave}>Save choices</Button>
          <Button onClick={props.onAcceptAll}>Accept all</Button>
        </div>
      )}
    >
      <div class="consent-body">
        <div class="consent-row">
          <div>
            <p class="consent-title">Essential cookies</p>
            <p class="consent-description">Required for core site functionality.</p>
          </div>
          <input type="checkbox" checked disabled aria-label="Essential cookies" />
        </div>

        <div class="consent-row">
          <div>
            <p class="consent-title">Analytics cookies</p>
            <p class="consent-description">Helps us understand what people search for.</p>
          </div>
          <input
            type="checkbox"
            checked={analyticsEnabled()}
            onInput={(event) => setAnalyticsEnabled(event.currentTarget.checked)}
            aria-label="Analytics cookies"
          />
        </div>

        <div class="consent-row">
          <div>
            <p class="consent-title">Use precise location</p>
            <p class="consent-description">Shows events near you and enriches search results.</p>
          </div>
          <input
            type="checkbox"
            checked={locationEnabled()}
            onInput={(event) => setLocationEnabled(event.currentTarget.checked)}
            aria-label="Use precise location"
          />
        </div>
      </div>
    </BaseModal>
  );
}

export default ConsentModal;
