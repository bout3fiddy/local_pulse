import { For, Show, createEffect, createSignal, on, type Accessor } from 'solid-js';
import { BaseModal, Button, ErrorMessage, ModalShell } from '@/components/ui';
import { MAX_CITIES, MIN_CITIES } from '@/constants/onboarding';
import { useAvatarCrop } from '@/hooks/useAvatarCrop';
import { useCityInput } from '@/hooks/useCityInput';
import { updateUserProfile, uploadUserAvatar } from '@/lib/api/users';
import { getAccessToken, useAuth } from '@/stores/auth';

interface OnboardingModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

type AvatarUpdate = string | null | undefined;
type AvatarCropState = ReturnType<typeof useAvatarCrop>;

interface AvatarPickerProps {
  avatarUrl: Accessor<string | null>;
  onOpenFilePicker: () => void;
  onRemoveAvatar: () => void;
}

interface AvatarCropModalProps {
  avatarCrop: AvatarCropState;
  onSaveCrop: () => void;
}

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

function AvatarPicker(props: AvatarPickerProps) {
  return (
    <button
      type="button"
      class="onboarding-avatar-clickable"
      onClick={props.onOpenFilePicker}
      aria-label={props.avatarUrl() ? 'Change avatar' : 'Upload avatar'}
    >
      <div class="onboarding-avatar-preview">
        <Show
          when={props.avatarUrl()}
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
            src={props.avatarUrl()!}
            alt="Avatar preview"
            class="onboarding-avatar-image"
            loading="lazy"
            decoding="async"
          />
          <div class="onboarding-avatar-overlay" aria-hidden="true">
            <svg viewBox="0 0 24 24" fill="currentColor">
              <path d="M12 15.2a3.2 3.2 0 1 0 0-6.4 3.2 3.2 0 0 0 0 6.4z" />
              <path d="M9 2L7.17 4H4c-1.1 0-2 .9-2 2v12c0 1.1.9 2 2 2h16c1.1 0 2-.9 2-2V6c0-1.1-.9-2-2-2h-3.17L15 2H9zm3 15c-2.76 0-5-2.24-5-5s2.24-5 5-5 5 2.24 5 5-2.24 5-5 5z" />
            </svg>
          </div>
        </Show>
      </div>
      <Show when={props.avatarUrl()}>
        <span
          class="onboarding-avatar-remove"
          onClick={(e) => {
            e.preventDefault();
            e.stopPropagation();
            props.onRemoveAvatar();
          }}
          role="button"
          tabIndex={0}
          aria-label="Remove avatar"
          onKeyDown={(e) => {
            if (e.key === 'Enter' || e.key === ' ') {
              e.preventDefault();
              e.stopPropagation();
              props.onRemoveAvatar();
            }
          }}
        >
          ×
        </span>
      </Show>
    </button>
  );
}

function AvatarCropModal(props: AvatarCropModalProps) {
  let cropImageRef: HTMLImageElement | undefined;

  return (
    <ModalShell
      open={props.avatarCrop.cropModalOpen()}
      onOpenChange={() => {
        // The crop modal is closed explicitly via cancel/save handlers.
      }}
      zIndexVar="--z-modal-nested"
      overlayClass="modal-overlay"
      overlayProps={{ onClick: () => props.avatarCrop.cancelCrop() }}
      contentClass="modal-content avatar-crop-dialog"
      contentProps={{
        'aria-label': 'Crop avatar',
        onKeyDown: (e: KeyboardEvent) => {
          if (e.key === 'Escape') {
            e.preventDefault();
            props.avatarCrop.cancelCrop();
          }
        },
      }}
    >
      <div class="avatar-crop-header">
        <div class="avatar-crop-title">Crop Avatar</div>
        <button
          type="button"
          class="avatar-crop-close"
          onClick={() => props.avatarCrop.cancelCrop()}
          aria-label="Close"
        >
          ×
        </button>
      </div>

      <div class="avatar-crop-body">
        <div class="avatar-crop-container">
          <Show when={props.avatarCrop.cropImageUrl()}>
            <img
              ref={cropImageRef}
              src={props.avatarCrop.cropImageUrl()!}
              alt="Image to crop"
              onLoad={() => {
                if (cropImageRef) {
                  void props.avatarCrop.initCropper(cropImageRef);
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
          onClick={() => props.avatarCrop.openFilePicker()}
        >
          Change
        </button>
        <button
          type="button"
          class="avatar-crop-btn avatar-crop-btn--primary"
          onClick={props.onSaveCrop}
          disabled={!props.avatarCrop.cropperReady()}
        >
          Save
        </button>
      </div>
    </ModalShell>
  );
}

function OnboardingModal(props: OnboardingModalProps) {
  const { profile, refreshProfile } = useAuth();
  const [displayName, setDisplayName] = createSignal('');
  const [saving, setSaving] = createSignal(false);
  const [errorMessage, setErrorMessage] = createSignal<string | null>(null);
  const [avatarRemoved, setAvatarRemoved] = createSignal(false);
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
  };

  createEffect(
    on(
      () => props.open,
      (open) => {
        if (!open) return;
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

      const avatarPath = await resolveAvatarUpdate(avatarCrop, avatarRemoved(), token);
      await updateUserProfile(
        buildProfileUpdatePayload(displayName(), cityInput.cities(), avatarPath),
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
      avatarCrop.cancelCrop();
    }
  };

  return (
    <>
      <BaseModal
        open={props.open}
        onOpenChange={(open) => {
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
            <Button
              variant="action"
              onClick={handleSave}
              loading={saving()}
              disabled={!canSave() || saving()}
            >
              Save profile
            </Button>
          </div>
        }
      >
        <div class="onboarding-body">
          <ErrorMessage message={errorMessage()} variant="banner" color="magenta" />

          <div class="onboarding-profile-row">
            <AvatarPicker
              avatarUrl={displayedAvatarUrl}
              onOpenFilePicker={avatarCrop.openFilePicker}
              onRemoveAvatar={handleRemoveAvatar}
            />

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
            </div>
          </div>
        </div>
      </BaseModal>

      <AvatarCropModal avatarCrop={avatarCrop} onSaveCrop={() => void handleCropSave()} />
    </>
  );
}

export default OnboardingModal;
