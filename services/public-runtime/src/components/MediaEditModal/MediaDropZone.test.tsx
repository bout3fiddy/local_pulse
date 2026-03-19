import { fireEvent, render } from '@solidjs/testing-library';
import { describe, expect, it, vi } from 'vitest';
import MediaDropZone from './MediaDropZone';

const showErrorMock = vi.fn();

vi.mock('@/lib/toast/runtime', () => ({
  showError: (...args: unknown[]) => showErrorMock(...args),
}));

describe('MediaDropZone', () => {
  it('rejects drops that exceed aggregate media limits before staging files', () => {
    const onFiles = vi.fn();
    const { container } = render(() => (
      <MediaDropZone existingMediaCount={0} existingVideoCount={0} onFiles={onFiles} />
    ));

    const input = container.querySelector('input[type="file"]');
    expect(input).not.toBeNull();

    showErrorMock.mockReset();
    fireEvent.change(input!, {
      target: {
        files: [
          new File(['1'], 'one.jpg', { type: 'image/jpeg' }),
          new File(['2'], 'two.jpg', { type: 'image/jpeg' }),
          new File(['3'], 'three.jpg', { type: 'image/jpeg' }),
          new File(['4'], 'four.jpg', { type: 'image/jpeg' }),
        ],
      },
    });

    expect(onFiles).not.toHaveBeenCalled();
    expect(showErrorMock).toHaveBeenCalledWith('You can upload up to 3 files total.');
  });
});
