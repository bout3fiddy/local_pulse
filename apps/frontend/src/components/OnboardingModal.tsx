import { For, Show, createEffect, createSignal, on } from 'solid-js';
import { Button, ErrorMessage, ModalShell } from '@/components/ui';
import { buildModalSurfaceClass } from '@/components/ui/modalPrimitives';
import AvatarCropModal from '@/components/onboarding/AvatarCropModal';
import AvatarPicker from '@/components/onboarding/AvatarPicker';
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
        <div class="flex items-center justify-between px-5 py-4">
          <h2 class="font-mono text-sm font-bold uppercase tracking-wider text-accent-blue">
            Tell us about you
          </h2>
          <button
            type="button"
            onClick={() => handleModalOpenChange(false)}
            class="close-btn"
            aria-label="Close"
          />
        </div>
        <p class="px-5 pb-2 font-mono text-xs text-fg-tertiary">
          Add your name, cities you're interested in, and an optional avatar.
        </p>

        <div class="flex-1 overflow-y-auto">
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
      </ModalShell>

      <AvatarCropModal avatarCrop={avatarCrop} onSaveCrop={() => void handleCropSave()} />
    </>
  );
}

export default OnboardingModal;
