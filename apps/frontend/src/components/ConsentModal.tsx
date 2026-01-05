import { createEffect, createSignal } from 'solid-js';
import { BaseModal, Button } from '@/components/ui';
import type { ConsentPreferences } from '@/lib/consent';

const CONSENT_COPY =
  'We never share your data with third parties. Your data stays anonymous and you can delete it anytime.';

interface ConsentModalProps {
  open: boolean;
  preferences: ConsentPreferences;
  onOpenChange: (open: boolean) => void;
  onSave: (preferences: ConsentPreferences) => void;
  onAcceptAll: () => void;
  onReject: () => void;
  onDeleteAnalytics: () => void;
}

function ConsentModal(props: ConsentModalProps) {
  const [analyticsEnabled, setAnalyticsEnabled] = createSignal(
    props.preferences.analytics === 'full'
  );
  const [locationEnabled, setLocationEnabled] = createSignal(props.preferences.location);

  createEffect(() => {
    if (props.open) {
      setAnalyticsEnabled(props.preferences.analytics === 'full');
      setLocationEnabled(props.preferences.location);
    }
  });

  const handleSave = () => {
    props.onSave({
      ...props.preferences,
      analytics: analyticsEnabled() ? 'full' : 'none',
      location: locationEnabled(),
    });
  };

  return (
    <BaseModal
      open={props.open}
      onOpenChange={props.onOpenChange}
      title="Privacy settings"
      description={CONSENT_COPY}
      size="md"
      scrollable
      footer={(
        <div class="consent-actions">
          <button
            type="button"
            class="consent-delete-btn"
            onClick={props.onDeleteAnalytics}
          >
            Delete my data
          </button>
          <div class="consent-actions-right">
            <Button variant="ghost" onClick={() => props.onOpenChange(false)}>Cancel</Button>
            <Button onClick={handleSave}>Save</Button>
          </div>
        </div>
      )}
    >
      <div class="consent-body">
        <div class="consent-row">
          <div class="consent-row-content">
            <p class="consent-title">Analytics</p>
            <p class="consent-description">Help us improve with anonymous usage data.</p>
          </div>
          <input
            type="checkbox"
            checked={analyticsEnabled()}
            onInput={(event) => setAnalyticsEnabled(event.currentTarget.checked)}
            aria-label="Analytics"
          />
        </div>

        <div class="consent-row">
          <div class="consent-row-content">
            <p class="consent-title">Precise location</p>
            <p class="consent-description">Shows events near you.</p>
          </div>
          <input
            type="checkbox"
            checked={locationEnabled()}
            onInput={(event) => setLocationEnabled(event.currentTarget.checked)}
            aria-label="Precise location"
          />
        </div>
      </div>
    </BaseModal>
  );
}

export default ConsentModal;
