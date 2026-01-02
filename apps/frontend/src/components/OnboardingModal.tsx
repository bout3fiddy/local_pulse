import { createEffect, createSignal, For, on, Show } from 'solid-js';
import { Dialog as KobalteDialog } from '@kobalte/core/dialog';
import { BaseModal, Button, ErrorMessage } from '@/components/ui';
import { MAX_CITIES, MIN_CITIES } from '@/constants/onboarding';
import { getAccessToken, useAuth } from '@/stores/auth';
import { updateUserProfile, uploadUserAvatar } from '@/lib/api/users';
import { useAvatarCrop } from '@/hooks/useAvatarCrop';

interface OnboardingModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

function OnboardingModal(props: OnboardingModalProps) {
  const { profile, refreshProfile } = useAuth();
  const [displayName, setDisplayName] = createSignal('');
  const [cities, setCities] = createSignal<string[]>([]);
  const [cityInput, setCityInput] = createSignal('');
  const [saving, setSaving] = createSignal(false);
  const [errorMessage, setErrorMessage] = createSignal<string | null>(null);
  const [avatarRemoved, setAvatarRemoved] = createSignal(false);

  // Use the tested avatar crop hook
  const avatarCrop = useAvatarCrop();

  let cropImageRef: HTMLImageElement | undefined;
  let cityInputRef: HTMLInputElement | undefined;

  // Reset form state when modal opens - use `on` to only track props.open explicitly
  createEffect(
    on(
      () => props.open,
      (open) => {
        if (!open) return;
        const currentProfile = profile();
        setDisplayName(currentProfile?.display_name ?? '');
        setCities(currentProfile?.cities ?? []);
        setCityInput('');
        setErrorMessage(null);
        // Reset avatar state when modal opens
        avatarCrop.removeAvatar();
        setAvatarRemoved(false);
      }
    )
  );

  // Get the avatar URL to display - prefer newly cropped, then existing profile (unless removed)
  const displayAvatarUrl = () => {
    // If user cropped a new avatar, show that
    if (avatarCrop.croppedAvatarUrl()) return avatarCrop.croppedAvatarUrl();
    // If user explicitly removed avatar, show nothing
    if (avatarRemoved()) return null;
    // Otherwise show existing profile avatar
    return profile()?.avatar_url || null;
  };

  const handleRemoveAvatar = () => {
    avatarCrop.removeAvatar();
    setAvatarRemoved(true);
  };

  const addCity = (city: string) => {
    const trimmed = city.trim();
    if (!trimmed) return;
    if (cities().length >= MAX_CITIES) return;
    if (cities().some((c) => c.toLowerCase() === trimmed.toLowerCase())) return;

    setCities((prev) => [...prev, trimmed]);
    setCityInput('');
    cityInputRef?.focus();
  };

  const removeCity = (city: string) => {
    setCities((prev) => prev.filter((c) => c !== city));
    cityInputRef?.focus();
  };

  const handleCityKeyDown = (e: KeyboardEvent) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      addCity(cityInput());
    } else if (e.key === 'Backspace' && !cityInput() && cities().length > 0) {
      const currentCities = cities();
      removeCity(currentCities[currentCities.length - 1]);
    }
  };

  const canSave = () =>
    displayName().trim().length > 0 && cities().length >= MIN_CITIES;

  const handleSave = async () => {
    if (!canSave()) return;
    setSaving(true);
    setErrorMessage(null);

    try {
      const token = getAccessToken();
      if (!token) {
        throw new Error('Not authenticated');
      }

      // Determine avatar_path value:
      // - undefined: no change (keep existing)
      // - null: user removed avatar
      // - string: new avatar uploaded
      let avatarPath: string | null | undefined = undefined;

      const avatarFile = avatarCrop.croppedAvatarFile();
      if (avatarFile) {
        // User uploaded a new avatar
        const uploadResponse = await uploadUserAvatar(avatarFile, token);
        avatarPath = uploadResponse.avatar_path;
      } else if (avatarRemoved()) {
        // User explicitly removed their avatar
        avatarPath = null;
      }
      // Otherwise avatarPath stays undefined (no change)

      await updateUserProfile(
        {
          display_name: displayName().trim(),
          cities: cities(),
          ...(avatarPath !== undefined && { avatar_path: avatarPath }),
        },
        token
      );

      await refreshProfile();
      props.onOpenChange(false);
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Failed to save profile';
      setErrorMessage(message);
    } finally {
      setSaving(false);
    }
  };

  const handleCropSave = async () => {
    try {
      await avatarCrop.saveCrop();
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Failed to crop image';
      setErrorMessage(message);
      // Also close the crop modal on error so user can see the error message
      avatarCrop.cancelCrop();
    }
  };

  return (
    <>
      <BaseModal
        open={props.open}
        onOpenChange={(open) => {
          // Don't close if crop modal is open (prevents closing when interacting with crop modal)
          if (!open && avatarCrop.cropModalOpen()) return;
          props.onOpenChange(open);
        }}
        title="Tell us about you"
        description="Add your name, cities you're interested in, and an optional avatar."
        size="md"
        scrollable
        footer={
          <div class="onboarding-actions">
            <Button variant="ghost" onClick={() => props.onOpenChange(false)} disabled={saving()}>
              Not now
            </Button>
            <Button variant="action" onClick={handleSave} loading={saving()} disabled={!canSave() || saving()}>
              Save profile
            </Button>
          </div>
        }
      >
        <div class="onboarding-body">
          <ErrorMessage message={errorMessage()} variant="banner" color="magenta" />

          <div class="onboarding-profile-row">
            <button
              type="button"
              class="onboarding-avatar-clickable"
              onClick={() => avatarCrop.openFilePicker()}
              aria-label={displayAvatarUrl() ? 'Change avatar' : 'Upload avatar'}
            >
              <div class="onboarding-avatar-preview">
                <Show
                  when={displayAvatarUrl()}
                  fallback={
                    <span class="onboarding-avatar-placeholder">
                      <svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
                        <path d="M12 12c2.21 0 4-1.79 4-4s-1.79-4-4-4-4 1.79-4 4 1.79 4 4 4zm0 2c-2.67 0-8 1.34-8 4v2h16v-2c0-2.66-5.33-4-8-4z" />
                      </svg>
                      <span class="onboarding-avatar-hint">Upload</span>
                    </span>
                  }
                >
                  <img
                    src={displayAvatarUrl()!}
                    alt="Avatar preview"
                    class="onboarding-avatar-image"
                  />
                  <div class="onboarding-avatar-overlay" aria-hidden="true">
                    <svg viewBox="0 0 24 24" fill="currentColor">
                      <path d="M12 15.2a3.2 3.2 0 1 0 0-6.4 3.2 3.2 0 0 0 0 6.4z" />
                      <path d="M9 2L7.17 4H4c-1.1 0-2 .9-2 2v12c0 1.1.9 2 2 2h16c1.1 0 2-.9 2-2V6c0-1.1-.9-2-2-2h-3.17L15 2H9zm3 15c-2.76 0-5-2.24-5-5s2.24-5 5-5 5 2.24 5 5-2.24 5-5 5z" />
                    </svg>
                  </div>
                </Show>
              </div>
              <Show when={displayAvatarUrl()}>
                <span
                  class="onboarding-avatar-remove"
                  onClick={(e) => {
                    e.preventDefault();
                    e.stopPropagation();
                    handleRemoveAvatar();
                  }}
                  role="button"
                  tabIndex={0}
                  aria-label="Remove avatar"
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      e.preventDefault();
                      e.stopPropagation();
                      handleRemoveAvatar();
                    }
                  }}
                >
                  ×
                </span>
              </Show>
            </button>

            <div class="onboarding-profile-fields">
              <div class="onboarding-field">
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
                  Cities <span class="onboarding-hint">({cities().length}/{MAX_CITIES})</span>
                </label>
                <div class="onboarding-tags-input">
                  <For each={cities()}>
                    {(city) => (
                      <span class="onboarding-tag">
                        {city}
                        <button
                          type="button"
                          class="onboarding-tag-remove"
                          onClick={() => removeCity(city)}
                          aria-label={`Remove ${city}`}
                        >
                          ×
                        </button>
                      </span>
                    )}
                  </For>
                  <Show when={cities().length < MAX_CITIES}>
                    <input
                      ref={cityInputRef}
                      type="text"
                      class="onboarding-tags-field"
                      value={cityInput()}
                      placeholder={cities().length === 0 ? 'Type a city and press Enter' : 'Add another...'}
                      onInput={(e) => setCityInput(e.currentTarget.value)}
                      onKeyDown={handleCityKeyDown}
                    />
                  </Show>
                </div>
              </div>
            </div>
          </div>
        </div>
      </BaseModal>

      {/* Avatar Crop Modal - using Kobalte Dialog for proper focus management */}
      <KobalteDialog
        open={avatarCrop.cropModalOpen()}
        onOpenChange={() => {
          // Don't use onOpenChange to close - it interferes with saveCrop.
          // The modal is closed explicitly via cancelCrop() or saveCrop().
        }}
        modal={true}
      >
        <KobalteDialog.Portal>
          <KobalteDialog.Overlay
            class="avatar-crop-modal"
            onClick={() => avatarCrop.cancelCrop()}
          />
          <div class="avatar-crop-modal-positioner">
            <KobalteDialog.Content
              class="avatar-crop-dialog"
              onKeyDown={(e: KeyboardEvent) => {
                if (e.key === 'Escape') {
                  e.preventDefault();
                  avatarCrop.cancelCrop();
                }
              }}
            >
              <div class="avatar-crop-header">
                <KobalteDialog.Title class="avatar-crop-title">Crop Avatar</KobalteDialog.Title>
                <button
                  type="button"
                  class="avatar-crop-close"
                  onClick={() => avatarCrop.cancelCrop()}
                  aria-label="Close"
                >
                  ×
                </button>
              </div>

              <div class="avatar-crop-body">
                <div class="avatar-crop-container">
                  <Show when={avatarCrop.cropImageUrl()}>
                    <img
                      ref={cropImageRef}
                      src={avatarCrop.cropImageUrl()!}
                      alt="Image to crop"
                      onLoad={() => {
                        if (cropImageRef) {
                          void avatarCrop.initCropper(cropImageRef);
                        }
                      }}
                    />
                  </Show>
                </div>
              </div>

              <div class="avatar-crop-footer">
                <button
                  type="button"
                  class="avatar-crop-btn avatar-crop-btn--ghost"
                  onClick={() => avatarCrop.openFilePicker()}
                >
                  Change
                </button>
                <button
                  type="button"
                  class="avatar-crop-btn avatar-crop-btn--primary"
                  onClick={() => void handleCropSave()}
                  disabled={!avatarCrop.cropperReady()}
                >
                  Save
                </button>
              </div>
            </KobalteDialog.Content>
          </div>
        </KobalteDialog.Portal>
      </KobalteDialog>
    </>
  );
}

export default OnboardingModal;
