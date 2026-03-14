import { createEffect, createSignal } from 'solid-js';
import { Button, ModalShell } from '@/components/ui';
import { buildModalSurfaceClass } from '@/components/ui/modalPrimitives';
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

  createEffect(() => {
    if (props.open) {
      setAnalyticsEnabled(props.preferences.analytics === 'full');
    }
  });

  const handleSave = () => {
    props.onSave({
      ...props.preferences,
      analytics: analyticsEnabled() ? 'full' : 'none',
    });
  };

  const contentClass = () =>
    buildModalSurfaceClass({
      size: 'md',
      mobileSheet: true,
      scrollable: true,
    });

  return (
    <ModalShell open={props.open} onOpenChange={props.onOpenChange} contentClass={contentClass()}>
      <div class="modal-sheet-handle" aria-hidden="true" />
      <div class="flex items-center justify-between px-5 py-4">
        <h2 class="modal-section-title">
          Privacy settings
        </h2>
        <button
          type="button"
          onClick={() => props.onOpenChange(false)}
          class="close-btn"
          aria-label="Close"
        />
      </div>
      <p class="modal-subtitle">
        {CONSENT_COPY}
      </p>

      <div class="min-h-0 flex-1 overflow-y-auto">
        <div class="consent-body">
          <div class="consent-row">
            <div class="consent-row-content">
              <p class="consent-title">Analytics</p>
              <p class="consent-description">Help us improve with anonymous usage data.</p>
            </div>
            <button
              type="button"
              role="switch"
              aria-checked={analyticsEnabled()}
              aria-label="Analytics"
              class={`consent-toggle ${analyticsEnabled() ? 'consent-toggle--on' : ''}`}
              onClick={() => setAnalyticsEnabled(!analyticsEnabled())}
            >
              <span class="consent-toggle-thumb" />
            </button>
          </div>
        </div>
      </div>

      <div class="flex-shrink-0">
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
            <Button variant="action" onClick={handleSave}>Save</Button>
          </div>
        </div>
      </div>
    </ModalShell>
  );
}

export default ConsentModal;
