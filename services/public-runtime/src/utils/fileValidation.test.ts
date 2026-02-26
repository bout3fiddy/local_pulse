import { describe, it, expect } from 'vitest';
import {
  validateImageFile,
  ACCEPTED_IMAGE_TYPES,
  MAX_IMAGE_FILE_SIZE_BYTES,
  MAX_IMAGE_FILE_SIZE_MB,
} from './fileValidation';

function createMockFile(type: string, sizeInBytes: number): File {
  // We only validate against `file.type` and `file.size`. Avoid allocating multi-MB blobs in tests.
  return { type, size: sizeInBytes } as unknown as File;
}

describe('fileValidation', () => {
  describe('validateImageFile', () => {
    it('accepts valid JPEG file', () => {
      const file = createMockFile('image/jpeg', 1024);
      expect(validateImageFile(file)).toBeNull();
    });

    it('accepts valid PNG file', () => {
      const file = createMockFile('image/png', 1024);
      expect(validateImageFile(file)).toBeNull();
    });

    it('accepts valid WebP file', () => {
      const file = createMockFile('image/webp', 1024);
      expect(validateImageFile(file)).toBeNull();
    });

    it('rejects invalid file type', () => {
      const file = createMockFile('image/gif', 1024);
      const error = validateImageFile(file);

      expect(error).not.toBeNull();
      expect(error).toContain('Invalid file type');
    });

    it('rejects PDF files', () => {
      const file = createMockFile('application/pdf', 1024);
      expect(validateImageFile(file)).toContain('Invalid file type');
    });

    it('rejects files exceeding size limit', () => {
      const tooLarge = MAX_IMAGE_FILE_SIZE_BYTES + 1;
      const file = createMockFile('image/jpeg', tooLarge);
      const error = validateImageFile(file);

      expect(error).not.toBeNull();
      expect(error).toContain('too large');
      expect(error).toContain(String(MAX_IMAGE_FILE_SIZE_MB));
    });

    it('accepts files at exactly max size', () => {
      const file = createMockFile('image/jpeg', MAX_IMAGE_FILE_SIZE_BYTES);
      expect(validateImageFile(file)).toBeNull();
    });
  });

  describe('constants', () => {
    it('exports correct accepted types', () => {
      expect(ACCEPTED_IMAGE_TYPES).toContain('image/jpeg');
      expect(ACCEPTED_IMAGE_TYPES).toContain('image/png');
      expect(ACCEPTED_IMAGE_TYPES).toContain('image/webp');
    });

    it('MAX_IMAGE_FILE_SIZE_BYTES matches MB calculation', () => {
      expect(MAX_IMAGE_FILE_SIZE_BYTES).toBe(MAX_IMAGE_FILE_SIZE_MB * 1024 * 1024);
    });
  });
});
