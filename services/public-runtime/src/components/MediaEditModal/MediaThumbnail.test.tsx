import { fireEvent, render, screen } from '@solidjs/testing-library';
import { describe, expect, it, vi } from 'vitest';
import MediaThumbnail from './MediaThumbnail';

describe('MediaThumbnail', () => {
  it('does not bubble replace clicks to the thumbnail selection handler', () => {
    const onSetPrimary = vi.fn();
    const onSelect = vi.fn();

    render(() => (
      <MediaThumbnail
        item={{
          id: 'server-1',
          src: '/secondary.jpg',
          media_type: 'image',
          sort_order: 1,
          is_primary: false,
        }}
        isSelected={false}
        multipleItems
        onSetPrimary={onSetPrimary}
        onReplace={() => undefined}
        onDelete={() => undefined}
        onSelect={onSelect}
      />
    ));

    fireEvent.click(screen.getByTitle('Replace'));

    expect(onSetPrimary).not.toHaveBeenCalled();
    expect(onSelect).not.toHaveBeenCalled();
  });
});
