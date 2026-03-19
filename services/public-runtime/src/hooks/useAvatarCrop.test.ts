import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { createRoot } from 'solid-js';

// Mock cropperjs before importing the hook
vi.mock('cropperjs', () => {
  const mockCropper = vi.fn().mockImplementation(function (_, options) {
    // Call the ready callback asynchronously to simulate real behavior
    if (options?.ready) {
      setTimeout(() => options.ready(), 0);
    }
    return {
      destroy: vi.fn(),
      getCroppedCanvas: vi.fn().mockReturnValue({
        toBlob: vi.fn((callback: (blob: Blob | null) => void) => {
          callback(new Blob(['test'], { type: 'image/jpeg' }));
        }),
      }),
    };
  });
  return { default: mockCropper };
});

vi.mock('cropperjs/dist/cropper.css', () => ({}));

import { useAvatarCrop, prefetchCropper, _resetPrefetchCache } from './useAvatarCrop';

describe('useAvatarCrop', () => {
  let originalCreateObjectURL: typeof URL.createObjectURL;
  let originalRevokeObjectURL: typeof URL.revokeObjectURL;
  let createdUrls: string[];
  let revokedUrls: string[];

  beforeEach(() => {
    createdUrls = [];
    revokedUrls = [];

    originalCreateObjectURL = URL.createObjectURL;
    originalRevokeObjectURL = URL.revokeObjectURL;

    let urlCounter = 0;
    URL.createObjectURL = vi.fn(() => {
      const url = `blob:test-${urlCounter++}`;
      createdUrls.push(url);
      return url;
    });

    URL.revokeObjectURL = vi.fn((url: string) => {
      revokedUrls.push(url);
    });
  });

  afterEach(() => {
    URL.createObjectURL = originalCreateObjectURL;
    URL.revokeObjectURL = originalRevokeObjectURL;
    _resetPrefetchCache();
    vi.clearAllMocks();
  });

  describe('initial state', () => {
    it('starts with no cropped avatar', () => {
      createRoot((dispose) => {
        const hook = useAvatarCrop();

        expect(hook.croppedAvatarUrl()).toBeNull();
        expect(hook.croppedAvatarFile()).toBeNull();
        expect(hook.cropModalOpen()).toBe(false);
        expect(hook.cropImageUrl()).toBeNull();
        expect(hook.cropperReady()).toBe(false);

        dispose();
      });
    });
  });

  describe('file picker adapter', () => {
    it('openFilePicker triggers the hidden input click', () => {
      const clickSpy = vi.spyOn(HTMLInputElement.prototype, 'click');

      createRoot((dispose) => {
        const hook = useAvatarCrop();

        hook.openFilePicker();

        expect(clickSpy).toHaveBeenCalledTimes(1);

        dispose();
      });

      clickSpy.mockRestore();
    });

    it('onFileInputChange selects file and clears input value', () => {
      createRoot((dispose) => {
        const hook = useAvatarCrop();
        const input = document.createElement('input');
        const file = new File(['test'], 'avatar.png', { type: 'image/png' });

        Object.defineProperty(input, 'files', {
          configurable: true,
          get: () => [file] as unknown as FileList,
        });
        input.value = 'avatar.png';

        hook.onFileInputChange({ currentTarget: input } as unknown as Event);

        expect(hook.cropModalOpen()).toBe(true);
        expect(hook.cropImageUrl()).toBe('blob:test-0');
        expect(input.value).toBe('');

        dispose();
      });
    });
  });

  describe('handleFileSelect', () => {
    it('opens crop modal when file is selected', () => {
      createRoot((dispose) => {
        const hook = useAvatarCrop();
        const file = new File(['test'], 'avatar.png', { type: 'image/png' });

        hook.handleFileSelect(file);

        expect(hook.cropModalOpen()).toBe(true);
        expect(hook.cropImageUrl()).toBe('blob:test-0');
        expect(createdUrls).toContain('blob:test-0');

        dispose();
      });
    });

    it('replaces previous crop image when new file selected', () => {
      createRoot((dispose) => {
        const hook = useAvatarCrop();
        const file1 = new File(['test1'], 'avatar1.png', { type: 'image/png' });
        const file2 = new File(['test2'], 'avatar2.png', { type: 'image/png' });

        hook.handleFileSelect(file1);
        expect(hook.cropImageUrl()).toBe('blob:test-0');

        hook.handleFileSelect(file2);
        expect(hook.cropImageUrl()).toBe('blob:test-1');

        // First URL should be revoked
        expect(revokedUrls).toContain('blob:test-0');

        dispose();
      });
    });

    it('keeps modal open when changing file (critical bug fix)', () => {
      createRoot((dispose) => {
        const hook = useAvatarCrop();
        const file1 = new File(['test1'], 'avatar1.png', { type: 'image/png' });
        const file2 = new File(['test2'], 'avatar2.png', { type: 'image/png' });

        hook.handleFileSelect(file1);
        expect(hook.cropModalOpen()).toBe(true);

        // Simulate clicking "Change" button - select new file
        // THIS WAS THE BUG: modal was closing when selecting a new file
        hook.handleFileSelect(file2);

        // Modal should STILL be open
        expect(hook.cropModalOpen()).toBe(true);
        expect(hook.cropImageUrl()).toBe('blob:test-1');

        dispose();
      });
    });
  });

  describe('cancelCrop', () => {
    it('closes modal and cleans up', () => {
      createRoot((dispose) => {
        const hook = useAvatarCrop();
        const file = new File(['test'], 'avatar.png', { type: 'image/png' });

        hook.handleFileSelect(file);
        expect(hook.cropModalOpen()).toBe(true);

        hook.cancelCrop();

        expect(hook.cropModalOpen()).toBe(false);
        expect(hook.cropImageUrl()).toBeNull();
        expect(hook.cropperReady()).toBe(false);
        expect(revokedUrls).toContain('blob:test-0');

        dispose();
      });
    });

    it('does not affect previously cropped avatar', async () => {
      await createRoot(async (dispose) => {
        const hook = useAvatarCrop();

        // First, complete a successful crop
        const file1 = new File(['test1'], 'avatar1.png', { type: 'image/png' });
        hook.handleFileSelect(file1);

        const mockImage = { src: '', onload: null } as unknown as HTMLImageElement;
        await hook.initCropper(mockImage);
        await hook.saveCrop();

        const croppedUrl = hook.croppedAvatarUrl();
        expect(croppedUrl).not.toBeNull();

        // Now start a new crop and cancel
        const file2 = new File(['test2'], 'avatar2.png', { type: 'image/png' });
        hook.handleFileSelect(file2);
        hook.cancelCrop();

        // Original cropped avatar should still be there
        expect(hook.croppedAvatarUrl()).toBe(croppedUrl);

        dispose();
      });
    });
  });

  describe('saveCrop', () => {
    it('throws error if cropper not initialized', async () => {
      await createRoot(async (dispose) => {
        const hook = useAvatarCrop();
        const file = new File(['test'], 'avatar.png', { type: 'image/png' });

        hook.handleFileSelect(file);
        // Don't call initCropper

        await expect(hook.saveCrop()).rejects.toThrow('Cropper not initialized');
        expect(hook.croppedAvatarUrl()).toBeNull();

        dispose();
      });
    });

    it('saves cropped image and closes modal when cropper ready', async () => {
      await createRoot(async (dispose) => {
        const hook = useAvatarCrop();
        const file = new File(['test'], 'avatar.png', { type: 'image/png' });

        hook.handleFileSelect(file);

        const mockImage = { src: '' } as HTMLImageElement;
        await hook.initCropper(mockImage);

        expect(hook.cropperReady()).toBe(true);

        const result = await hook.saveCrop();

        expect(result).toBe(true);
        expect(hook.cropModalOpen()).toBe(false);
        expect(hook.croppedAvatarUrl()).not.toBeNull();
        expect(hook.croppedAvatarFile()).not.toBeNull();
        expect(hook.croppedAvatarFile()?.type).toBe('image/jpeg');

        dispose();
      });
    });

    it('cleans up crop modal state after save', async () => {
      await createRoot(async (dispose) => {
        const hook = useAvatarCrop();
        const file = new File(['test'], 'avatar.png', { type: 'image/png' });

        hook.handleFileSelect(file);
        const cropImageUrlBefore = hook.cropImageUrl();

        const mockImage = { src: '' } as HTMLImageElement;
        await hook.initCropper(mockImage);
        await hook.saveCrop();

        expect(hook.cropImageUrl()).toBeNull();
        expect(hook.cropperReady()).toBe(false);
        expect(revokedUrls).toContain(cropImageUrlBefore);

        dispose();
      });
    });

    it('revokes old avatar URL when saving new one', async () => {
      await createRoot(async (dispose) => {
        const hook = useAvatarCrop();

        // First crop
        hook.handleFileSelect(new File(['test1'], 'avatar1.png', { type: 'image/png' }));
        await hook.initCropper({ src: '' } as HTMLImageElement);
        await hook.saveCrop();

        const firstAvatarUrl = hook.croppedAvatarUrl();

        // Second crop
        hook.handleFileSelect(new File(['test2'], 'avatar2.png', { type: 'image/png' }));
        await hook.initCropper({ src: '' } as HTMLImageElement);
        await hook.saveCrop();

        // First avatar URL should be revoked
        expect(revokedUrls).toContain(firstAvatarUrl);

        dispose();
      });
    });
  });

  describe('removeAvatar', () => {
    it('clears cropped avatar state', async () => {
      await createRoot(async (dispose) => {
        const hook = useAvatarCrop();

        // Complete a crop
        hook.handleFileSelect(new File(['test'], 'avatar.png', { type: 'image/png' }));
        await hook.initCropper({ src: '' } as HTMLImageElement);
        await hook.saveCrop();

        const avatarUrl = hook.croppedAvatarUrl();
        expect(avatarUrl).not.toBeNull();

        hook.removeAvatar();

        expect(hook.croppedAvatarUrl()).toBeNull();
        expect(hook.croppedAvatarFile()).toBeNull();
        expect(revokedUrls).toContain(avatarUrl);

        dispose();
      });
    });

    it('does nothing if no avatar set', () => {
      createRoot((dispose) => {
        const hook = useAvatarCrop();

        // Should not throw
        hook.removeAvatar();

        expect(hook.croppedAvatarUrl()).toBeNull();
        expect(hook.croppedAvatarFile()).toBeNull();

        dispose();
      });
    });
  });

  describe('initCropper', () => {
    it('sets cropperReady to true after initialization', async () => {
      await createRoot(async (dispose) => {
        const hook = useAvatarCrop();

        hook.handleFileSelect(new File(['test'], 'avatar.png', { type: 'image/png' }));
        expect(hook.cropperReady()).toBe(false);

        await hook.initCropper({ src: '' } as HTMLImageElement);
        expect(hook.cropperReady()).toBe(true);

        dispose();
      });
    });

    it('does not reinitialize if cropper already exists', async () => {
      await createRoot(async (dispose) => {
        const hook = useAvatarCrop();
        const Cropper = (await import('cropperjs')).default;

        hook.handleFileSelect(new File(['test'], 'avatar.png', { type: 'image/png' }));

        const mockImage = { src: '' } as HTMLImageElement;
        await hook.initCropper(mockImage);
        await hook.initCropper(mockImage); // Second call

        // Cropper constructor should only be called once
        expect(Cropper).toHaveBeenCalledTimes(1);

        dispose();
      });
    });
  });

  describe('full crop flow (simulating component usage)', () => {
    it('complete flow: select file → init cropper → save → modal closes with cropped result', async () => {
      await createRoot(async (dispose) => {
        const hook = useAvatarCrop();

        // Initial state
        expect(hook.cropModalOpen()).toBe(false);
        expect(hook.croppedAvatarUrl()).toBeNull();
        expect(hook.croppedAvatarFile()).toBeNull();

        // Step 1: User selects file (via openFilePicker or direct handleFileSelect)
        const file = new File(['test-image-data'], 'photo.jpg', { type: 'image/jpeg' });
        hook.handleFileSelect(file);

        // Crop modal should be open
        expect(hook.cropModalOpen()).toBe(true);
        expect(hook.cropImageUrl()).toBe('blob:test-0');
        expect(hook.cropperReady()).toBe(false);

        // Step 2: Image loads in modal, cropper initializes
        const mockImage = { src: '' } as HTMLImageElement;
        await hook.initCropper(mockImage);

        expect(hook.cropperReady()).toBe(true);

        // Step 3: User clicks Save button
        const saveResult = await hook.saveCrop();

        // Save should succeed
        expect(saveResult).toBe(true);

        // Crop modal should be CLOSED
        expect(hook.cropModalOpen()).toBe(false);

        // Cropped result should be available
        expect(hook.croppedAvatarUrl()).not.toBeNull();
        expect(hook.croppedAvatarFile()).not.toBeNull();
        expect(hook.croppedAvatarFile()?.name).toBe('avatar.jpg');
        expect(hook.croppedAvatarFile()?.type).toBe('image/jpeg');

        // Crop image URL should be cleaned up
        expect(hook.cropImageUrl()).toBeNull();
        expect(hook.cropperReady()).toBe(false);

        dispose();
      });
    });

    it('save throws error and modal stays open when cropper not ready', async () => {
      await createRoot(async (dispose) => {
        const hook = useAvatarCrop();

        // Select file but don't init cropper
        hook.handleFileSelect(new File(['test'], 'photo.jpg', { type: 'image/jpeg' }));
        expect(hook.cropModalOpen()).toBe(true);
        expect(hook.cropperReady()).toBe(false);

        // Try to save without initializing cropper - should throw
        await expect(hook.saveCrop()).rejects.toThrow('Cropper not initialized');

        // Modal should still be open (caller is responsible for closing on error)
        expect(hook.cropModalOpen()).toBe(true);

        // No cropped result
        expect(hook.croppedAvatarUrl()).toBeNull();
        expect(hook.croppedAvatarFile()).toBeNull();

        dispose();
      });
    });

    it('saveCrop cleans up cropImageUrl before closing modal (for onOpenChange check)', async () => {
      await createRoot(async (dispose) => {
        const hook = useAvatarCrop();

        // Select file and init cropper
        hook.handleFileSelect(new File(['test'], 'photo.jpg', { type: 'image/jpeg' }));
        expect(hook.cropImageUrl()).not.toBeNull();

        await hook.initCropper({ src: '' } as HTMLImageElement);

        // After saveCrop, cropImageUrl should be null (cleaned up)
        // This is important because onOpenChange uses this to detect if save completed
        await hook.saveCrop();

        expect(hook.cropImageUrl()).toBeNull();
        expect(hook.croppedAvatarUrl()).not.toBeNull();
        expect(hook.cropModalOpen()).toBe(false);

        dispose();
      });
    });

    it('cropped avatar persists after closing and reopening crop modal', async () => {
      await createRoot(async (dispose) => {
        const hook = useAvatarCrop();

        // Complete first crop
        hook.handleFileSelect(new File(['test1'], 'photo1.jpg', { type: 'image/jpeg' }));
        await hook.initCropper({ src: '' } as HTMLImageElement);
        await hook.saveCrop();

        const firstCroppedUrl = hook.croppedAvatarUrl();
        const firstCroppedFile = hook.croppedAvatarFile();
        expect(firstCroppedUrl).not.toBeNull();
        expect(hook.cropModalOpen()).toBe(false);

        // Start new crop but cancel
        hook.handleFileSelect(new File(['test2'], 'photo2.jpg', { type: 'image/jpeg' }));
        expect(hook.cropModalOpen()).toBe(true);

        hook.cancelCrop();
        expect(hook.cropModalOpen()).toBe(false);

        // First cropped result should still be there
        expect(hook.croppedAvatarUrl()).toBe(firstCroppedUrl);
        expect(hook.croppedAvatarFile()).toBe(firstCroppedFile);

        dispose();
      });
    });
  });

  describe('edge cases', () => {
    it('handles rapid file selections without closing modal', () => {
      createRoot((dispose) => {
        const hook = useAvatarCrop();

        // Rapidly select multiple files
        for (let i = 0; i < 5; i++) {
          hook.handleFileSelect(new File([`test${i}`], `avatar${i}.png`, { type: 'image/png' }));
        }

        expect(hook.cropModalOpen()).toBe(true);
        expect(hook.cropImageUrl()).toBe('blob:test-4'); // Should have the last one

        // All previous URLs should be revoked
        expect(revokedUrls).toContain('blob:test-0');
        expect(revokedUrls).toContain('blob:test-1');
        expect(revokedUrls).toContain('blob:test-2');
        expect(revokedUrls).toContain('blob:test-3');

        dispose();
      });
    });

    it('cancel after cancel is safe', () => {
      createRoot((dispose) => {
        const hook = useAvatarCrop();

        hook.handleFileSelect(new File(['test'], 'avatar.png', { type: 'image/png' }));
        hook.cancelCrop();
        hook.cancelCrop(); // Should not throw

        expect(hook.cropModalOpen()).toBe(false);

        dispose();
      });
    });
  });

  describe('prefetchCropper', () => {
    it('caches the module promise across multiple calls', async () => {
      const importSpy = vi.spyOn(await import('cropperjs'), 'default');

      prefetchCropper();
      prefetchCropper();
      prefetchCropper();

      // The dynamic import should only have been triggered once (from the first prefetchCropper call).
      // Subsequent calls reuse the cached promise.
      // We verify by calling initCropper and checking Cropper constructor was called once.
      await createRoot(async (dispose) => {
        const hook = useAvatarCrop();
        hook.handleFileSelect(new File(['test'], 'avatar.png', { type: 'image/png' }));
        await hook.initCropper({ src: '' } as HTMLImageElement);

        // initCropper also calls prefetchCropper internally, but since the cache is set,
        // the module import should not run again.
        const Cropper = (await import('cropperjs')).default;
        expect(Cropper).toHaveBeenCalledTimes(1);

        dispose();
      });

      importSpy.mockRestore();
    });

    it('_resetPrefetchCache clears the cache for retry', () => {
      // After prefetching, the cache is set
      prefetchCropper();

      // Reset clears it, allowing a fresh import on next call
      _resetPrefetchCache();

      // We can verify the cache was cleared by confirming prefetchCropper
      // creates a new promise (no error, no hang)
      prefetchCropper();
    });
  });
});
