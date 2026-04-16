import { For, Show, createEffect, createSignal, on } from 'solid-js';
import { Button } from '@/components/ui';
import ErrorMessage from '@/design-system/primitives/ErrorMessage';
import ModalShell from '@/design-system/primitives/ModalShell';
import { buildModalSurfaceClass } from '@/design-system/primitives/modalPrimitives';
import AvatarCropModal from '@/components/onboarding/AvatarCropModal';
import AvatarPicker from '@/components/onboarding/AvatarPicker';
import { MAX_CITIES, MIN_CITIES } from '@/constants/onboarding';
import { prefetchCropper, useAvatarCrop } from '@/hooks/useAvatarCrop';
import { useCityInput } from '@/hooks/useCityInput';
import { LEGAL_CONTACT_EMAIL } from '@/content/legal/constants';
import { updateUserProfile, uploadUserAvatar } from '@/lib/api/users';
import { safeGetItem, safeSetItem } from '@/lib/safeStorage';
import { showError } from '@/lib/toast/runtime';
import { getAccessToken, useAuth } from '@/stores/auth';

type ModalTab = 'profile' | 'privacy';

const ANALYTICS_STORAGE_KEY = 'lp_analytics_consent';

interface OnboardingModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

type AvatarUpdate = string | null | undefined;
type AvatarCropState = ReturnType<typeof useAvatarCrop>;

async function resolveAvatarUpdate(
  avatarCrop: AvatarCropState,
  avatarRemoved: boolean,
  token: string
): Promise<AvatarUpdate> {
  const avatarFile = avatarCrop.croppedAvatarFile();
  if (avatarFile) {
    const uploadResponse = await uploadUserAvatar(avatarFile, token);
    return uploadResponse.avatar_path;
  }

  if (avatarRemoved) {
    return null;
  }

  return undefined;
}

function buildProfileUpdatePayload(
  displayName: string,
  cities: string[],
  avatarPath: AvatarUpdate
): { display_name?: string; cities?: string[]; avatar_path?: string | null } {
  const payload: { display_name?: string; cities?: string[]; avatar_path?: string | null } = {};
  const trimmed = displayName.trim();
  if (trimmed) {
    payload.display_name = trimmed;
  }
  if (cities.length > 0) {
    payload.cities = cities;
  }
  if (avatarPath !== undefined) {
    payload.avatar_path = avatarPath;
  }
  return payload;
}

function resolveDisplayAvatarUrl(
  croppedAvatarUrl: string | null,
  avatarRemoved: boolean,
  profileAvatarUrl: string | null
): string | null {
  if (croppedAvatarUrl) return croppedAvatarUrl;
  if (avatarRemoved) return null;
  return profileAvatarUrl;
}

function readAnalyticsConsent(): boolean {
  return safeGetItem(ANALYTICS_STORAGE_KEY) !== 'false';
}

function OnboardingModal(props: OnboardingModalProps) {
  const { profile, refreshProfile } = useAuth();
  const [activeTab, setActiveTab] = createSignal<ModalTab>('profile');
  const [displayName, setDisplayName] = createSignal('');
  const [saving, setSaving] = createSignal(false);
  const [errorMessage, setErrorMessage] = createSignal<string | null>(null);
  const [avatarRemoved, setAvatarRemoved] = createSignal(false);
  const [analyticsEnabled, setAnalyticsEnabled] = createSignal(readAnalyticsConsent());
  const cityInput = useCityInput({
    maxCities: MAX_CITIES,
    onFocusInput: () => cityInputRef?.focus(),
  });
  const avatarCrop = useAvatarCrop();

  let cityInputRef: HTMLInputElement | undefined;

  const displayedAvatarUrl = () =>
    resolveDisplayAvatarUrl(avatarCrop.croppedAvatarUrl(), avatarRemoved(), profile()?.avatar_url ?? null);

  const resetFormState = () => {
    const currentProfile = profile();
    setDisplayName(currentProfile?.display_name ?? '');
    cityInput.setCities(currentProfile?.cities ?? []);
    cityInput.setCityInput('');
    setErrorMessage(null);
    avatarCrop.removeAvatar();
    setAvatarRemoved(false);
    setActiveTab('profile');
    setAnalyticsEnabled(readAnalyticsConsent());
  };

  createEffect(
    on(
      () => props.open,
      (open) => {
        if (!open) return;
        prefetchCropper();
        resetFormState();
      }
    )
  );

  const handleRemoveAvatar = () => {
    avatarCrop.removeAvatar();
    setAvatarRemoved(true);
  };

  const canSave = () => {
    const hasDisplayName = displayName().trim().length > 0;
    const hasCities = cityInput.cities().length >= MIN_CITIES;
    const hasAvatarUpdate = Boolean(avatarCrop.croppedAvatarFile()) || avatarRemoved();
    return hasDisplayName || hasCities || hasAvatarUpdate;
  };

  const handleCityFieldKeyDown = (event: KeyboardEvent) => {
    if (event.key === 'Enter') {
      event.preventDefault();
      cityInput.addCity();
      return;
    }

    if (event.key === 'Backspace' && !cityInput.cityInput() && cityInput.cities().length > 0) {
      const currentCities = cityInput.cities();
      cityInput.removeCity(currentCities[currentCities.length - 1]);
    }
  };

  const handleSave = async () => {
    if (!canSave()) return;
    setSaving(true);
    setErrorMessage(null);

    try {
      const token = getAccessToken();
      if (!token) {
        throw new Error('Not authenticated');
      }

      // Dual error channels: avatar upload failures are non-fatal (toast),
      // while profile-save failures are blocking (inline error message).
      // This lets users complete onboarding even if the avatar CDN is down.
      let avatarPath: AvatarUpdate;
      let avatarError: string | null = null;
      try {
        avatarPath = await resolveAvatarUpdate(avatarCrop, avatarRemoved(), token);
      } catch (err) {
        avatarPath = undefined;
        avatarError = err instanceof Error ? err.message : 'Failed to upload avatar';
      }

      await updateUserProfile(
        buildProfileUpdatePayload(displayName(), cityInput.cities(), avatarPath),
        token
      );

      await refreshProfile();
      props.onOpenChange(false);

      if (avatarError) {
        showError(avatarError);
      }
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Failed to save profile';
      setErrorMessage(message);
    } finally {
      setSaving(false);
    }
  };

  const handlePrivacySave = () => {
    safeSetItem(ANALYTICS_STORAGE_KEY, analyticsEnabled() ? 'true' : 'false');
    props.onOpenChange(false);
  };

  const handleDeleteMyData = () => {
    if (typeof window === 'undefined') return;
    const subject = encodeURIComponent('Delete my data');
    window.location.href = `mailto:${LEGAL_CONTACT_EMAIL}?subject=${subject}`;
  };

  const handleCropSave = async () => {
    try {
      await avatarCrop.saveCrop();
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Failed to crop image';
      setErrorMessage(message);
      avatarCrop.cancelCrop();
    }
  };

  const contentClass = () =>
    buildModalSurfaceClass({
      size: 'md',
      mobileSheet: false,
      scrollable: true,
    });

  const handleModalOpenChange = (open: boolean) => {
    if (!open && avatarCrop.cropModalOpen()) return;
    props.onOpenChange(open);
  };

  return (
    <>
      <ModalShell
        open={props.open}
        onOpenChange={handleModalOpenChange}
        contentClass={contentClass()}
      >
        {/* Tab bar */}
        <div class="onboarding-tabs">
          <button
            type="button"
            class="onboarding-tab"
            classList={{ 'onboarding-tab--active': activeTab() === 'profile' }}
            onClick={() => setActiveTab('profile')}
          >
            Profile
          </button>
          <button
            type="button"
            class="onboarding-tab"
            classList={{ 'onboarding-tab--active': activeTab() === 'privacy' }}
            onClick={() => setActiveTab('privacy')}
          >
            Privacy
          </button>
        </div>

        {/* ── Profile tab ── */}
        <Show when={activeTab() === 'profile'}>
          <div class="onboarding-header">
            <div class="onboarding-header-row">
              <h2 class="onboarding-title">Tell us about you</h2>
              <button
                type="button"
                onClick={() => handleModalOpenChange(false)}
                class="close-btn"
                aria-label="Close"
              />
            </div>
            <p class="onboarding-desc">
              Personalize your experience so we can recommend events near you.
            </p>
          </div>

          <div class="flex-1 overflow-y-auto">
            <div class="onboarding-body">
              <div class="onboarding-avatar-center">
                <AvatarPicker
                  avatarUrl={displayedAvatarUrl}
                  onOpenFilePicker={avatarCrop.openFilePicker}
                  onRemoveAvatar={handleRemoveAvatar}
                />
              </div>

              <div class="onboarding-field pt-5">
                <label class="onboarding-label" for="display-name">
                  Display name <span class="onboarding-required">*</span>
                </label>
                <input
                  id="display-name"
                  type="text"
                  class="onboarding-input"
                  value={displayName()}
                  placeholder="Your name"
                  onInput={(e) => setDisplayName(e.currentTarget.value)}
                />
              </div>

              <div class="onboarding-field">
                <label class="onboarding-label">
                  Cities <span class="onboarding-hint">({cityInput.cities().length}/{MAX_CITIES})</span>
                </label>
                <div class="onboarding-tags-input">
                  <For each={cityInput.cities()}>
                    {(city) => (
                      <span class="onboarding-tag">
                        {city}
                        <button
                          type="button"
                          class="onboarding-tag-remove"
                          onClick={() => cityInput.removeCity(city)}
                          aria-label={`Remove ${city}`}
                        >
                          ×
                        </button>
                      </span>
                    )}
                  </For>
                  <Show when={cityInput.cities().length < MAX_CITIES}>
                    <input
                      ref={cityInputRef}
                      type="text"
                      class="onboarding-tags-field"
                      value={cityInput.cityInput()}
                      placeholder={
                        cityInput.cities().length === 0 ? 'Type a city and press Enter' : 'Add another...'
                      }
                      onInput={(e) => cityInput.setCityInput(e.currentTarget.value)}
                      onKeyDown={handleCityFieldKeyDown}
                    />
                  </Show>
                </div>
              </div>

              <ErrorMessage message={errorMessage()} variant="banner" color="magenta" />
            </div>
          </div>

          <div class="flex-shrink-0">
            <div class="onboarding-actions">
              <Button variant="ghost" onClick={() => handleModalOpenChange(false)} disabled={saving()}>
                Not now
              </Button>
              <Button
                variant="action"
                onClick={handleSave}
                loading={saving()}
                disabled={!canSave() || saving()}
              >
                Save profile
              </Button>
            </div>
          </div>
        </Show>

        {/* ── Privacy tab ── */}
        <Show when={activeTab() === 'privacy'}>
          <div class="onboarding-header">
            <div class="onboarding-header-row">
              <h2 class="onboarding-title">Privacy settings</h2>
              <button
                type="button"
                onClick={() => handleModalOpenChange(false)}
                class="close-btn"
                aria-label="Close"
              />
            </div>
            <p class="onboarding-privacy-desc">
              We never share your data with third parties. Your data stays anonymous and you can delete it anytime.
            </p>
          </div>

          <div class="flex-1 overflow-y-auto">
            <div class="consent-body">
              <div class="consent-row">
                <div class="consent-row-content">
                  <div class="consent-title">Analytics</div>
                  <div class="consent-description">
                    Help us improve with anonymous usage data.
                  </div>
                </div>
                <button
                  type="button"
                  class={`consent-toggle ${analyticsEnabled() ? 'consent-toggle--on' : ''}`}
                  onClick={() => setAnalyticsEnabled(!analyticsEnabled())}
                  role="switch"
                  aria-checked={analyticsEnabled()}
                  aria-label="Analytics consent"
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
                onClick={handleDeleteMyData}
              >
                Delete my data
              </button>
              <div class="consent-actions-right">
                <Button variant="ghost" onClick={() => handleModalOpenChange(false)}>
                  Cancel
                </Button>
                <Button variant="action" onClick={handlePrivacySave}>
                  Save
                </Button>
              </div>
            </div>
          </div>
        </Show>
      </ModalShell>

      <AvatarCropModal avatarCrop={avatarCrop} onSaveCrop={() => void handleCropSave()} />
    </>
  );
}

export default OnboardingModal;
