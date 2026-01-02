import { createEffect, createSignal, For, onCleanup, Show } from 'solid-js';
import { BaseModal, Button, ErrorMessage, Input } from '@/components/ui';
import { ONBOARDING_CITIES, ONBOARDING_MIN_SELECTION } from '@/constants/onboarding';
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
  const [selectedCities, setSelectedCities] = createSignal<string[]>([]);
  const [avatarFile, setAvatarFile] = createSignal<File | null>(null);
  const [avatarPreview, setAvatarPreview] = createSignal<string | null>(null);
  const [cropperActive, setCropperActive] = createSignal(false);
  const [saving, setSaving] = createSignal(false);
  const [errorMessage, setErrorMessage] = createSignal<string | null>(null);

  let imageRef: HTMLImageElement | undefined;
  let cropper: CropperType | undefined;
  let previewUrl: string | null = null;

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
    setSelectedCities(currentProfile?.cities ?? []);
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

  const toggleCity = (city: string) => {
    setSelectedCities((prev) => {
      if (prev.includes(city)) {
        return prev.filter((item) => item !== city);
      }
      return [...prev, city];
    });
  };

  const canSave = () =>
    displayName().trim().length > 0 && selectedCities().length >= ONBOARDING_MIN_SELECTION;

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
          cities: selectedCities(),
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
      description="Add a name, choose cities, and optionally upload an avatar."
      size="lg"
      scrollable
      footer={(
        <div class="onboarding-actions">
          <Button variant="ghost" onClick={() => props.onOpenChange(false)} disabled={saving()}>
            Not now
          </Button>
          <Button onClick={handleSave} loading={saving()} disabled={!canSave() || saving()}>
            Save profile
          </Button>
        </div>
      )}
    >
      <div class="onboarding-body">
        <ErrorMessage message={errorMessage()} variant="banner" color="magenta" class="mb-4" />

        <div class="onboarding-section">
          <Input
            label="Display name"
            value={displayName()}
            placeholder="Your name"
            onInput={(event) => {
              const target = event.currentTarget as HTMLInputElement | null;
              if (target) {
                setDisplayName(target.value);
              }
            }}
            required
          />
        </div>

        <div class="onboarding-section">
          <p class="onboarding-label">Cities you want to see</p>
          <div class="onboarding-cities">
            <For each={ONBOARDING_CITIES}>
              {(city) => (
                <label class="onboarding-city">
                  <input
                    type="checkbox"
                    checked={selectedCities().includes(city)}
                    onInput={() => toggleCity(city)}
                  />
                  <span>{city}</span>
                </label>
              )}
            </For>
          </div>
        </div>

        <div class="onboarding-section">
          <p class="onboarding-label">Avatar (optional)</p>
          <div class="onboarding-avatar">
            <div class="onboarding-avatar-preview">
              <Show when={avatarPreview()} fallback={<div class="onboarding-avatar-placeholder">No image</div>}>
                <img
                  ref={imageRef}
                  src={avatarPreview()!}
                  alt="Avatar preview"
                  onLoad={() => void initCropper()}
                  class="onboarding-avatar-image"
                />
              </Show>
            </div>
            <div class="onboarding-avatar-controls">
              <input
                type="file"
                accept="image/*"
                onChange={handleAvatarChange}
                class="onboarding-avatar-input"
              />
              <Show when={cropperActive()}>
                <Button variant="secondary" onClick={resetAvatar}>Remove image</Button>
              </Show>
            </div>
          </div>
        </div>
      </div>
    </BaseModal>
  );
}

export default OnboardingModal;
