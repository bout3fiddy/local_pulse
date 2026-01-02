import { createEffect, createSignal, For, onCleanup, Show } from 'solid-js';
import { BaseModal, Button, ErrorMessage, Input } from '@/components/ui';
import { MAX_CITIES, MIN_CITIES } from '@/constants/onboarding';
import { getAccessToken, useAuth } from '@/stores/auth';
import { updateUserProfile, uploadUserAvatar } from '@/lib/api/users';

type CropperType = import('cropperjs').default;

const AVATAR_PREVIEW_SIZE = 512;

interface OnboardingModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

function OnboardingModal(props: OnboardingModalProps) {
  const { profile, refreshProfile } = useAuth();
  const [displayName, setDisplayName] = createSignal('');
  const [cities, setCities] = createSignal<string[]>([]);
  const [cityInput, setCityInput] = createSignal('');
  const [avatarFile, setAvatarFile] = createSignal<File | null>(null);
  const [avatarPreview, setAvatarPreview] = createSignal<string | null>(null);
  const [cropperActive, setCropperActive] = createSignal(false);
  const [saving, setSaving] = createSignal(false);
  const [errorMessage, setErrorMessage] = createSignal<string | null>(null);

  let imageRef: HTMLImageElement | undefined;
  let cropper: CropperType | undefined;
  let previewUrl: string | null = null;
  let cityInputRef: HTMLInputElement | undefined;

  const resetAvatar = () => {
    if (cropper) {
      cropper.destroy();
      cropper = undefined;
    }
    setCropperActive(false);
    setAvatarFile(null);
    setAvatarPreview(null);
    if (previewUrl) {
      URL.revokeObjectURL(previewUrl);
      previewUrl = null;
    }
  };

  onCleanup(() => {
    resetAvatar();
  });

  createEffect(() => {
    if (!props.open) return;
    const currentProfile = profile();
    setDisplayName(currentProfile?.display_name ?? '');
    setCities(currentProfile?.cities ?? []);
    setCityInput('');
    setErrorMessage(null);
  });

  createEffect(() => {
    const file = avatarFile();
    if (!file) {
      resetAvatar();
      return;
    }
    if (previewUrl) {
      URL.revokeObjectURL(previewUrl);
    }
    previewUrl = URL.createObjectURL(file);
    setAvatarPreview(previewUrl);
  });

  const initCropper = async () => {
    if (!imageRef || cropper || !avatarPreview()) return;

    const [{ default: Cropper }] = await Promise.all([
      import('cropperjs'),
      import('cropperjs/dist/cropper.css'),
    ]);

    if (!imageRef) return;

    cropper = new Cropper(imageRef, {
      aspectRatio: 1,
      viewMode: 1,
      autoCropArea: 1,
      responsive: true,
      guides: false,
      center: true,
      background: false,
      dragMode: 'move',
      cropBoxMovable: true,
      cropBoxResizable: true,
    });

    setCropperActive(true);
  };

  const handleAvatarChange = (event: Event) => {
    const target = event.currentTarget as HTMLInputElement;
    const file = target.files?.[0] ?? null;
    if (file) {
      setAvatarFile(file);
    }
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
      // Remove last city on backspace when input is empty
      const currentCities = cities();
      removeCity(currentCities[currentCities.length - 1]);
    }
  };

  const canSave = () =>
    displayName().trim().length > 0 && cities().length >= MIN_CITIES;

  const getCroppedAvatarFile = async (): Promise<File | null> => {
    if (!cropper || !avatarFile()) return avatarFile();

    const canvas = cropper.getCroppedCanvas({
      width: AVATAR_PREVIEW_SIZE,
      height: AVATAR_PREVIEW_SIZE,
      imageSmoothingEnabled: true,
      imageSmoothingQuality: 'high',
    });

    const blob = await new Promise<Blob | null>((resolve) => {
      canvas.toBlob(
        (result) => resolve(result),
        'image/jpeg',
        0.92
      );
    });

    if (!blob) return null;
    return new File([blob], 'avatar.jpg', { type: 'image/jpeg' });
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

      let avatarPath: string | null = null;
      if (avatarFile()) {
        const croppedFile = await getCroppedAvatarFile();
        if (croppedFile) {
          const uploadResponse = await uploadUserAvatar(croppedFile, token);
          avatarPath = uploadResponse.avatar_path;
        }
      }

      await updateUserProfile(
        {
          display_name: displayName().trim(),
          cities: cities(),
          avatar_path: avatarPath,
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

  return (
    <BaseModal
      open={props.open}
      onOpenChange={props.onOpenChange}
      title="Tell us about you"
      description="Add your name, cities you're interested in, and an optional avatar."
      size="md"
      scrollable
      footer={(
        <div class="onboarding-actions">
          <Button variant="ghost" onClick={() => props.onOpenChange(false)} disabled={saving()}>
            Not now
          </Button>
          <Button variant="action" onClick={handleSave} loading={saving()} disabled={!canSave() || saving()}>
            Save profile
          </Button>
        </div>
      )}
    >
      <div class="onboarding-body">
        <ErrorMessage message={errorMessage()} variant="banner" color="magenta" />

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
                placeholder={cities().length === 0 ? "Type a city and press Enter" : "Add another..."}
                onInput={(e) => setCityInput(e.currentTarget.value)}
                onKeyDown={handleCityKeyDown}
              />
            </Show>
          </div>
        </div>

        <div class="onboarding-field">
          <label class="onboarding-label">Avatar <span class="onboarding-optional">(optional)</span></label>
          <div class="onboarding-avatar">
            <div class="onboarding-avatar-preview">
              <Show when={avatarPreview()} fallback={<span class="onboarding-avatar-placeholder">?</span>}>
                <img
                  ref={imageRef}
                  src={avatarPreview()!}
                  alt="Avatar preview"
                  onLoad={() => void initCropper()}
                  class="onboarding-avatar-image"
                />
              </Show>
            </div>
            <div class="onboarding-avatar-actions">
              <label class="onboarding-upload-btn">
                <input
                  type="file"
                  accept="image/*"
                  onChange={handleAvatarChange}
                  class="sr-only"
                />
                {avatarPreview() ? 'Change' : 'Upload'}
              </label>
              <Show when={cropperActive()}>
                <button type="button" class="onboarding-remove-btn" onClick={resetAvatar}>
                  Remove
                </button>
              </Show>
            </div>
          </div>
        </div>
      </div>
    </BaseModal>
  );
}

export default OnboardingModal;
