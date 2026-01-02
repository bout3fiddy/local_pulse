import { createEffect, createSignal, For, onCleanup, Show } from 'solid-js';
import { useNavigate } from '@solidjs/router';
import { PageContainer, PageHeader, Section } from '@/components/layout';
import { Button, ErrorMessage, Input } from '@/components/ui';
import { UserIcon } from '@/components/icons';
import { MAX_CITIES, MIN_CITIES } from '@/constants/onboarding';
import { getAccessToken, useAuth } from '@/stores/auth';
import { updateUserProfile, uploadUserAvatar } from '@/lib/api/users';

type CropperType = import('cropperjs').default;

const AVATAR_PREVIEW_SIZE = 512;

function Profile() {
  const navigate = useNavigate();
  const { user, profile, refreshProfile, initialized } = useAuth();

  const [displayName, setDisplayName] = createSignal('');
  const [cities, setCities] = createSignal<string[]>([]);
  const [cityInput, setCityInput] = createSignal('');
  const [avatarFile, setAvatarFile] = createSignal<File | null>(null);
  const [avatarPreview, setAvatarPreview] = createSignal<string | null>(null);
  const [cropperActive, setCropperActive] = createSignal(false);
  const [saving, setSaving] = createSignal(false);
  const [errorMessage, setErrorMessage] = createSignal<string | null>(null);
  const [successMessage, setSuccessMessage] = createSignal<string | null>(null);

  let imageRef: HTMLImageElement | undefined;
  let cropper: CropperType | undefined;
  let previewUrl: string | null = null;
  let cityInputRef: HTMLInputElement | undefined;

  // Redirect to home if not authenticated
  createEffect(() => {
    if (initialized() && !user()) {
      navigate('/', { replace: true });
    }
  });

  // Load profile data when available
  createEffect(() => {
    const currentProfile = profile();
    if (currentProfile) {
      setDisplayName(currentProfile.display_name ?? '');
      setCities(currentProfile.cities ?? []);
      setAvatarPreview(currentProfile.avatar_url ?? null);
    }
  });

  const resetAvatar = () => {
    if (cropper) {
      cropper.destroy();
      cropper = undefined;
    }
    setCropperActive(false);
    setAvatarFile(null);
    // Reset to current profile avatar
    setAvatarPreview(profile()?.avatar_url ?? null);
    if (previewUrl) {
      URL.revokeObjectURL(previewUrl);
      previewUrl = null;
    }
  };

  onCleanup(() => {
    if (cropper) {
      cropper.destroy();
    }
    if (previewUrl) {
      URL.revokeObjectURL(previewUrl);
    }
  });

  createEffect(() => {
    const file = avatarFile();
    if (!file) return;

    if (previewUrl) {
      URL.revokeObjectURL(previewUrl);
    }
    previewUrl = URL.createObjectURL(file);
    setAvatarPreview(previewUrl);
  });

  const initCropper = async () => {
    if (!imageRef || cropper || !avatarFile()) return;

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
      canvas.toBlob((result) => resolve(result), 'image/jpeg', 0.92);
    });

    if (!blob) return null;
    return new File([blob], 'avatar.jpg', { type: 'image/jpeg' });
  };

  const handleSave = async () => {
    if (!canSave()) return;
    setSaving(true);
    setErrorMessage(null);
    setSuccessMessage(null);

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
      setSuccessMessage('Profile updated successfully!');
      // Clear the file input after successful save
      setAvatarFile(null);
      if (cropper) {
        cropper.destroy();
        cropper = undefined;
      }
      setCropperActive(false);
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Failed to save profile';
      setErrorMessage(message);
    } finally {
      setSaving(false);
    }
  };

  // Show loading state while checking auth
  if (!initialized()) {
    return (
      <PageContainer maxWidth="2xl">
        <div class="flex items-center justify-center py-20">
          <span class="text-fg-tertiary">Loading...</span>
        </div>
      </PageContainer>
    );
  }

  // Don't render if not authenticated (will redirect)
  if (!user()) {
    return null;
  }

  return (
    <PageContainer maxWidth="2xl">
      <PageHeader
        title="Your Profile"
        description="Update your display name, cities, and avatar."
      />

      <div class="space-y-8">
        <ErrorMessage message={errorMessage()} variant="banner" color="magenta" />

        <Show when={successMessage()}>
          <div class="p-4 rounded border border-accent-green bg-accent-green-10 text-accent-green-text font-mono text-sm">
            {successMessage()}
          </div>
        </Show>

        <Section>
          <h2 class="profile-section-title">Display Name</h2>
          <Input
            value={displayName()}
            placeholder="Your name"
            onInput={(event) => setDisplayName((event.currentTarget as HTMLInputElement).value)}
            required
          />
        </Section>

        <Section>
          <h2 class="profile-section-title">Cities <span class="text-fg-tertiary font-normal">({cities().length}/{MAX_CITIES})</span></h2>
          <p class="text-fg-tertiary text-sm mb-4">
            Add up to {MAX_CITIES} cities you want to see events from.
          </p>
          <div class="profile-tags-input">
            <For each={cities()}>
              {(city) => (
                <span class="profile-tag">
                  {city}
                  <button
                    type="button"
                    class="profile-tag-remove"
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
                class="profile-tags-field"
                value={cityInput()}
                placeholder={cities().length === 0 ? "Type a city and press Enter" : "Add another..."}
                onInput={(e) => setCityInput(e.currentTarget.value)}
                onKeyDown={handleCityKeyDown}
              />
            </Show>
          </div>
        </Section>

        <Section>
          <h2 class="profile-section-title">Avatar</h2>
          <div class="profile-avatar-section">
            <div class="profile-avatar-preview">
              <Show
                when={avatarPreview()}
                fallback={(
                  <div class="profile-avatar-placeholder">
                    <UserIcon class="profile-avatar-icon" />
                  </div>
                )}
              >
                <img
                  ref={imageRef}
                  src={avatarPreview()!}
                  alt="Avatar preview"
                  onLoad={() => {
                    if (avatarFile()) {
                      void initCropper();
                    }
                  }}
                  class="profile-avatar-image"
                />
              </Show>
            </div>
            <div class="profile-avatar-controls">
              <label class="profile-avatar-upload">
                <input
                  type="file"
                  accept="image/*"
                  onChange={handleAvatarChange}
                  class="sr-only"
                />
                <span class="profile-avatar-upload-btn">
                  {avatarPreview() ? 'Change photo' : 'Upload photo'}
                </span>
              </label>
              <Show when={cropperActive()}>
                <Button variant="secondary" size="sm" onClick={resetAvatar}>
                  Cancel
                </Button>
              </Show>
            </div>
          </div>
        </Section>

        <div class="profile-actions">
          <Button
            onClick={handleSave}
            loading={saving()}
            disabled={!canSave() || saving()}
          >
            Save Changes
          </Button>
        </div>
      </div>
    </PageContainer>
  );
}

export default Profile;
