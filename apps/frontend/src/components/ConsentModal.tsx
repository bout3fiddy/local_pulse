import { createEffect, createSignal } from 'solid-js';
import { BaseModal, Button } from '@/components/ui';
import type { AnalyticsLevel, ConsentPreferences } from '@/lib/consent';

const CONSENT_COPY =
  'Choose the level of anonymous analytics you are comfortable with. Minimal analytics are on by default, and richer analytics are opt-in. Location is only requested when you use location-dependent features.';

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
  const [analyticsLevel, setAnalyticsLevel] = createSignal<AnalyticsLevel>(
    props.preferences.analytics
  );
  const [locationEnabled, setLocationEnabled] = createSignal(props.preferences.location);

  createEffect(() => {
    if (props.open) {
      setAnalyticsLevel(props.preferences.analytics);
      setLocationEnabled(props.preferences.location);
    }
  });

  const handleSave = () => {
    props.onSave({
      ...props.preferences,
      analytics: analyticsLevel(),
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
          <Button variant="text" onClick={props.onReject}>Reject non-essential</Button>
          <Button variant="ghost" onClick={handleSave}>Save choices</Button>
          <Button onClick={props.onAcceptAll}>Accept all</Button>
        </div>
      )}
    >
      <div class="consent-body">
        <div class="consent-row">
          <div class="consent-row-content">
            <p class="consent-title">Essential cookies</p>
            <p class="consent-description">Required for core site functionality.</p>
          </div>
          <input type="checkbox" checked disabled aria-label="Essential cookies" />
        </div>

        <div class="consent-row">
          <div class="consent-row-content">
            <p class="consent-title">Analytics level</p>
            <p class="consent-description">
              Minimal analytics keep counts without a stable ID. Richer analytics add an
              anonymous ID so we can measure retention and funnels.
            </p>
            <div class="consent-options" role="radiogroup" aria-label="Analytics level">
              <label class="consent-option">
                <input
                  type="radio"
                  name="analytics-level"
                  value="minimal"
                  checked={analyticsLevel() === 'minimal'}
                  onInput={() => setAnalyticsLevel('minimal')}
                />
                <span class="consent-option-label">Keep minimal analytics</span>
                <span class="consent-option-help">Anonymous counts only, no stable ID.</span>
              </label>
              <label class="consent-option">
                <input
                  type="radio"
                  name="analytics-level"
                  value="full"
                  checked={analyticsLevel() === 'full'}
                  onInput={() => setAnalyticsLevel('full')}
                />
                <span class="consent-option-label">Enable richer analytics</span>
                <span class="consent-option-help">Adds an anonymous ID for DAU/MAU.</span>
              </label>
              <label class="consent-option">
                <input
                  type="radio"
                  name="analytics-level"
                  value="none"
                  checked={analyticsLevel() === 'none'}
                  onInput={() => setAnalyticsLevel('none')}
                />
                <span class="consent-option-label">Opt out of analytics</span>
                <span class="consent-option-help">No analytics events are stored.</span>
              </label>
            </div>
          </div>
        </div>

        <div class="consent-row">
          <div class="consent-row-content">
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

        <div class="consent-row consent-row--actions">
          <div class="consent-row-content">
            <p class="consent-title">Delete analytics data</p>
            <p class="consent-description">
              Removes events tied to your current anonymous ID and resets analytics storage.
            </p>
          </div>
          <Button variant="text" onClick={props.onDeleteAnalytics}>
            Delete my analytics data
          </Button>
        </div>
      </div>
    </BaseModal>
  );
}

export default ConsentModal;
