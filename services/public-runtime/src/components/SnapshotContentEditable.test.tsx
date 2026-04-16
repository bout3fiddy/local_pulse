import { render, fireEvent } from '@solidjs/testing-library';
import { describe, expect, it, vi } from 'vitest';
import SnapshotContentEditable from './SnapshotContentEditable';

function mountField(initial: string, onCommitIfChanged: (text: string) => void) {
  const result = render(() => (
    <SnapshotContentEditable
      initial={initial}
      onCommitIfChanged={onCommitIfChanged}
    />
  ));
  const el = result.container.querySelector(
    '[contenteditable]',
  ) as HTMLDivElement;
  return { ...result, el };
}

describe('SnapshotContentEditable', () => {
  it('seeds the element with the initial text', () => {
    const { el } = mountField('hello world', () => {});
    expect(el.innerText).toBe('hello world');
  });

  it('does not call onCommitIfChanged when the text is unchanged on blur', () => {
    const onCommit = vi.fn();
    const { el } = mountField('unchanged', onCommit);
    fireEvent.focus(el);
    fireEvent.blur(el);
    expect(onCommit).not.toHaveBeenCalled();
  });

  it('calls onCommitIfChanged when the text differs after blur', () => {
    const onCommit = vi.fn();
    const { el } = mountField('original', onCommit);
    el.innerText = 'edited';
    fireEvent.blur(el);
    expect(onCommit).toHaveBeenCalledTimes(1);
    expect(onCommit).toHaveBeenCalledWith('edited');
  });

  it('ignores whitespace-only changes relative to the snapshot', () => {
    const onCommit = vi.fn();
    const { el } = mountField('original', onCommit);
    el.innerText = '  original  ';
    fireEvent.blur(el);
    expect(onCommit).not.toHaveBeenCalled();
  });
});
