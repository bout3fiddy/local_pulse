import { createEffect, createSignal, For, Show } from 'solid-js';
import { useNavigate } from '@solidjs/router';
import { PageContainer, PageHeader, Section } from '@/components/layout';
import { Button, ErrorMessage, Input } from '@/components/ui';
import { UserIcon } from '@/components/icons';
import { MAX_CITIES, MIN_CITIES } from '@/constants/onboarding';
import { getAccessToken, useAuth } from '@/stores/auth';
import { updateUserProfile, uploadUserAvatar } from '@/lib/api/users';
import { useAvatarCrop } from '@/hooks/useAvatarCrop';
import { useCityInput } from '@/hooks/useCityInput';

const AVATAR_PREVIEW_SIZE = 512;

function Profile() {
  const navigate = useNavigate();
  const { user, profile, refreshProfile, initialized } = useAuth();

  const [displayName, setDisplayName] = createSignal('');
  const [selectedAvatarFile, setSelectedAvatarFile] = createSignal<File | null>(null);
  const [saving, setSaving] = createSignal(false);
  const [errorMessage, setErrorMessage] = createSignal<string | null>(null);
  const [successMessage, setSuccessMessage] = createSignal<string | null>(null);

  const avatarCrop = useAvatarCrop({ outputSize: AVATAR_PREVIEW_SIZE });
  const cityInput = useCityInput({
    maxCities: MAX_CITIES,
    onFocusInput: () => cityInputRef?.focus(),
  });

  let imageRef: HTMLImageElement | undefined;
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
      cityInput.setCities(currentProfile.cities ?? []);
      cityInput.setCityInput('');
      avatarCrop.cancelCrop();
      avatarCrop.removeAvatar();
      setSelectedAvatarFile(null);
    }
  });

  const resetAvatar = () => {
    avatarCrop.cancelCrop();
    avatarCrop.removeAvatar();
    setSelectedAvatarFile(null);
  };

  const handleAvatarChange = (event: Event) => {
    const target = event.currentTarget as HTMLInputElement;
    const file = target.files?.[0] ?? null;
    if (file) {
      setSelectedAvatarFile(file);
      avatarCrop.handleFileSelect(file);
    }
  };

  const canSave = () =>
    displayName().trim().length > 0 && cityInput.cities().length >= MIN_CITIES;

  const displayAvatarUrl = () => {
    if (avatarCrop.cropImageUrl()) return avatarCrop.cropImageUrl();
    if (avatarCrop.croppedAvatarUrl()) return avatarCrop.croppedAvatarUrl();
    return profile()?.avatar_url ?? null;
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

      let avatarFile = avatarCrop.croppedAvatarFile();
      if (!avatarFile && avatarCrop.cropImageUrl() && avatarCrop.cropperReady()) {
        await avatarCrop.saveCrop();
        avatarFile = avatarCrop.croppedAvatarFile();
      }

      const fallbackFile = selectedAvatarFile();
      const fileToUpload = avatarFile ?? fallbackFile;

      let avatarPath: string | undefined;
      if (fileToUpload) {
        const uploadResponse = await uploadUserAvatar(fileToUpload, token);
        avatarPath = uploadResponse.avatar_path;
      }

      const payload: { display_name: string; cities: string[]; avatar_path?: string } = {
        display_name: displayName().trim(),
        cities: cityInput.cities(),
      };
      if (avatarPath) {
        payload.avatar_path = avatarPath;
      }

      await updateUserProfile(payload, token);

      await refreshProfile();
      setSuccessMessage('Profile updated successfully!');
      // Clear the file input after successful save
      resetAvatar();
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
          <h2 class="profile-section-title">Cities <span class="text-fg-tertiary font-normal">({cityInput.cities().length}/{MAX_CITIES})</span></h2>
          <p class="text-fg-tertiary text-sm mb-4">
            Add up to {MAX_CITIES} cities you want to see events from.
          </p>
          <div class="profile-tags-input">
            <For each={cityInput.cities()}>
              {(city) => (
                <span class="profile-tag">
                  {city}
                  <button
                    type="button"
                    class="profile-tag-remove"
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
                class="profile-tags-field"
                value={cityInput.cityInput()}
                placeholder={cityInput.cities().length === 0 ? "Type a city and press Enter" : "Add another..."}
                onInput={(e) => cityInput.setCityInput(e.currentTarget.value)}
                onKeyDown={cityInput.handleCityKeyDown}
              />
            </Show>
          </div>
        </Section>

        <Section>
          <h2 class="profile-section-title">Avatar</h2>
          <div class="profile-avatar-section">
            <div class="profile-avatar-preview">
              <Show
                when={displayAvatarUrl()}
                fallback={(
                  <div class="profile-avatar-placeholder">
                    <UserIcon class="profile-avatar-icon" />
                  </div>
                )}
              >
                <img
                  ref={imageRef}
                  src={displayAvatarUrl()!}
                  alt="Avatar preview"
                  onLoad={() => {
                    if (imageRef && avatarCrop.cropImageUrl()) {
                      void avatarCrop.initCropper(imageRef);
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
                  {displayAvatarUrl() ? 'Change photo' : 'Upload photo'}
                </span>
              </label>
              <Show when={avatarCrop.cropModalOpen()}>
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
