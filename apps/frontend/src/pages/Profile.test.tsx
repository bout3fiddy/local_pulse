import { render, screen, fireEvent, waitFor } from '@solidjs/testing-library';
import { describe, expect, it, vi, beforeEach } from 'vitest';
import Profile from './Profile';

const updateUserProfileMock = vi.hoisted(() => vi.fn());
const uploadUserAvatarMock = vi.hoisted(() => vi.fn());
const refreshProfileMock = vi.hoisted(() => vi.fn());

const authState = vi.hoisted(() => ({
  user: { id: 'user-1', email: 'user@example.com' } as { id: string; email: string } | null,
  profile: {
    display_name: 'Old Name',
    cities: ['Amsterdam'],
    avatar_url: null,
  } as { display_name?: string | null; cities?: string[]; avatar_url?: string | null } | null,
  initialized: true,
}));

const avatarCropState = vi.hoisted(() => ({ file: null as File | null }));

vi.mock('@solidjs/router', () => ({
  useNavigate: () => vi.fn(),
}));

vi.mock('@/stores/auth', () => {
  return {
    useAuth: () => ({
      user: () => authState.user,
      profile: () => authState.profile,
      initialized: () => authState.initialized,
      refreshProfile: refreshProfileMock,
    }),
    getAccessToken: () => 'token-123',
  };
});

vi.mock('@/lib/api/users', () => ({
  updateUserProfile: (...args: unknown[]) => updateUserProfileMock(...args),
  uploadUserAvatar: (...args: unknown[]) => uploadUserAvatarMock(...args),
}));

vi.mock('@/hooks/useAvatarCrop', () => ({
  useAvatarCrop: () => ({
    croppedAvatarUrl: () => null,
    croppedAvatarFile: () => avatarCropState.file,
    cropModalOpen: () => false,
    cropImageUrl: () => null,
    cropperReady: () => false,
    openFilePicker: vi.fn(),
    handleFileSelect: (file: File) => {
      avatarCropState.file = file;
    },
    saveCrop: vi.fn().mockResolvedValue(true),
    cancelCrop: vi.fn(),
    removeAvatar: vi.fn(),
    initCropper: vi.fn(),
    onFileInputChange: vi.fn(),
  }),
}));

describe('Profile', () => {
  beforeEach(() => {
    updateUserProfileMock.mockReset();
    uploadUserAvatarMock.mockReset();
    refreshProfileMock.mockReset();
    authState.user = { id: 'user-1', email: 'user@example.com' };
    authState.profile = { display_name: 'Old Name', cities: ['Amsterdam'], avatar_url: null };
    authState.initialized = true;
    avatarCropState.file = null;
  });

  it('saves display name and cities', async () => {
    updateUserProfileMock.mockResolvedValueOnce({
      display_name: 'New Name',
      avatar_url: null,
      cities: ['Amsterdam', 'Paris'],
    });

    render(() => <Profile />);

    const nameInput = screen.getByPlaceholderText('Your name');
    fireEvent.input(nameInput, { target: { value: 'New Name' } });

    const cityInput = screen.getByPlaceholderText('Add another...');
    fireEvent.input(cityInput, { target: { value: 'Paris' } });
    fireEvent.keyDown(cityInput, { key: 'Enter' });

    const saveButton = screen.getByRole('button', { name: /save changes/i });
    fireEvent.click(saveButton);

    await waitFor(() => {
      expect(updateUserProfileMock).toHaveBeenCalledWith(
        {
          display_name: 'New Name',
          cities: ['Amsterdam', 'Paris'],
        },
        'token-123'
      );
    });

    await waitFor(() => {
      expect(refreshProfileMock).toHaveBeenCalled();
    });
  });

  it('uploads avatar when selected', async () => {
    updateUserProfileMock.mockResolvedValueOnce({
      display_name: 'Old Name',
      avatar_url: 'https://cdn.example/avatar.jpg',
      cities: ['Amsterdam'],
    });
    uploadUserAvatarMock.mockResolvedValueOnce({
      avatar_path: 'avatars/user-1/avatar.jpg',
      avatar_url: 'https://cdn.example/avatar.jpg',
    });

    render(() => <Profile />);

    const file = new File(['avatar'], 'avatar.png', { type: 'image/png' });
    const input = document.querySelector('.profile-avatar-upload input[type="file"]') as HTMLInputElement | null;
    expect(input).toBeTruthy();
    fireEvent.change(input as HTMLInputElement, { target: { files: [file] } });

    const saveButton = screen.getByRole('button', { name: /save changes/i });
    await waitFor(() => {
      expect(saveButton).not.toBeDisabled();
    });
    fireEvent.click(saveButton);

    await waitFor(() => {
      expect(uploadUserAvatarMock).toHaveBeenCalled();
    });

    await waitFor(() => {
      expect(updateUserProfileMock).toHaveBeenCalledWith(
        {
          display_name: 'Old Name',
          cities: ['Amsterdam'],
          avatar_path: 'avatars/user-1/avatar.jpg',
        },
        'token-123'
      );
    });
  });
});
