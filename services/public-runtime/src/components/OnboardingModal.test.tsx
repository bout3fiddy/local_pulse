import { fireEvent, render, screen, waitFor } from '@solidjs/testing-library';
import { describe, expect, it, vi, beforeEach } from 'vitest';
import type { JSX } from 'solid-js';
import OnboardingModal from './OnboardingModal';

const mockUpdateUserProfile = vi.fn();
const mockUploadUserAvatar = vi.fn();
const mockRefreshProfile = vi.fn();
const mockRemoveAvatar = vi.fn();
const mockOpenFilePicker = vi.fn();
const mockSaveCrop = vi.fn();
const mockCancelCrop = vi.fn();
const mockInitCropper = vi.fn();

let cropModalOpen = false;
let croppedAvatarFileValue: File | null = null;
let accessToken: string | null = 'test-token';
let profileValue: { display_name: string; cities: string[]; avatar_url: string | null } | null = {
  display_name: '',
  cities: [],
  avatar_url: null,
};

vi.mock('@/components/ui', () => ({
  Button: (props: {
    onClick?: () => void;
    children: JSX.Element;
    disabled?: boolean;
  }) => (
    <button type="button" onClick={props.onClick} disabled={props.disabled}>
      {props.children}
    </button>
  ),
}));

vi.mock('@/design-system/primitives/ModalShell', () => ({
  default: (props: { open: boolean; children: JSX.Element }) => (
    <div data-testid="modal-shell" data-open={props.open}>
      {props.children}
    </div>
  ),
}));

vi.mock('@/design-system/primitives/ErrorMessage', () => ({
  default: (props: { message?: string | null }) => <>{props.message ? <p>{props.message}</p> : null}</>,
}));

vi.mock('@/components/onboarding/AvatarPicker', () => ({
  default: () => <div data-testid="avatar-picker" />,
}));

vi.mock('@/components/onboarding/AvatarCropModal', () => ({
  default: () => <div data-testid="avatar-crop-modal" />,
}));

vi.mock('@/hooks/useAvatarCrop', () => ({
  prefetchCropper: vi.fn(),
  useAvatarCrop: () => ({
    croppedAvatarFile: () => croppedAvatarFileValue,
    croppedAvatarUrl: () => null,
    cropModalOpen: () => cropModalOpen,
    removeAvatar: mockRemoveAvatar,
    openFilePicker: mockOpenFilePicker,
    saveCrop: mockSaveCrop,
    cancelCrop: mockCancelCrop,
    initCropper: mockInitCropper,
    cropImageUrl: () => null,
    cropperReady: () => false,
  }),
}));

vi.mock('@/stores/auth', () => ({
  useAuth: () => ({
    profile: () => profileValue,
    refreshProfile: mockRefreshProfile,
  }),
  getAccessToken: () => accessToken,
  isAuthBypassed: () => false,
}));

const mockShowError = vi.fn();

vi.mock('@/lib/toast/runtime', () => ({
  showError: (...args: unknown[]) => mockShowError(...args),
}));

vi.mock('@/lib/api/users', () => ({
  updateUserProfile: (...args: unknown[]) => mockUpdateUserProfile(...args),
  uploadUserAvatar: (...args: unknown[]) => mockUploadUserAvatar(...args),
}));

describe('OnboardingModal', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    cropModalOpen = false;
    croppedAvatarFileValue = null;
    accessToken = 'test-token';
    profileValue = {
      display_name: '',
      cities: [],
      avatar_url: null,
    };
    mockRefreshProfile.mockResolvedValue(undefined);
    mockUpdateUserProfile.mockResolvedValue(undefined);
    mockUploadUserAvatar.mockResolvedValue({ avatar_path: '/avatar.png' });
    mockSaveCrop.mockResolvedValue(undefined);
    mockShowError.mockReturnValue('toast-id');
  });

  it('renders onboarding copy when open', () => {
    render(() => <OnboardingModal open={true} onOpenChange={vi.fn()} />);

    expect(screen.getByText('Tell us about you')).toBeInTheDocument();
    expect(
      screen.getByText(/Personalize your experience so we can recommend events near you/i)
    ).toBeInTheDocument();
  });

  it('closes when close button is clicked and crop modal is not open', () => {
    const onOpenChange = vi.fn();
    render(() => <OnboardingModal open={true} onOpenChange={onOpenChange} />);

    fireEvent.click(screen.getByRole('button', { name: 'Close' }));

    expect(onOpenChange).toHaveBeenCalledWith(false);
  });

  it('does not close when crop modal is open', () => {
    cropModalOpen = true;
    const onOpenChange = vi.fn();
    render(() => <OnboardingModal open={true} onOpenChange={onOpenChange} />);

    fireEvent.click(screen.getByRole('button', { name: 'Close' }));

    expect(onOpenChange).not.toHaveBeenCalled();
  });

  it('does not close from "Not now" while crop modal is open', () => {
    cropModalOpen = true;
    const onOpenChange = vi.fn();
    render(() => <OnboardingModal open={true} onOpenChange={onOpenChange} />);

    fireEvent.click(screen.getByRole('button', { name: /not now/i }));

    expect(onOpenChange).not.toHaveBeenCalled();
  });

  it('saves profile changes and closes on success', async () => {
    const onOpenChange = vi.fn();
    render(() => <OnboardingModal open={true} onOpenChange={onOpenChange} />);

    fireEvent.input(screen.getByLabelText(/Display name/i), {
      target: { value: 'Ada Lovelace' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Save profile' }));

    await waitFor(() => {
      expect(mockUpdateUserProfile).toHaveBeenCalledWith(
        { display_name: 'Ada Lovelace' },
        'test-token'
      );
    });
    expect(mockRefreshProfile).toHaveBeenCalledTimes(1);
    expect(onOpenChange).toHaveBeenCalledWith(false);
  });

  it('still saves profile when avatar upload fails (shows toast instead)', async () => {
    mockUploadUserAvatar.mockRejectedValue(new Error('Upload failed'));
    croppedAvatarFileValue = new File(['img'], 'avatar.jpg', { type: 'image/jpeg' });

    const onOpenChange = vi.fn();
    render(() => <OnboardingModal open={true} onOpenChange={onOpenChange} />);

    fireEvent.input(screen.getByLabelText(/Display name/i), {
      target: { value: 'Ada Lovelace' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Save profile' }));

    await waitFor(() => {
      expect(mockUpdateUserProfile).toHaveBeenCalledWith(
        { display_name: 'Ada Lovelace' },
        'test-token'
      );
    });
    expect(onOpenChange).toHaveBeenCalledWith(false);
    expect(mockShowError).toHaveBeenCalledWith('Upload failed');
  });
});
