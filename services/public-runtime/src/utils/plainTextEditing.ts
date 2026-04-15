/**
 * Force plain-text paste in contentEditable surfaces. Without this,
 * users pasting from a browser/document end up injecting styled HTML
 * (and screenshots) into the description field.
 */
export function handlePlainTextPaste(e: ClipboardEvent) {
  e.preventDefault();
  const text = e.clipboardData?.getData("text/plain") ?? "";
  if (!text) return;
  const sel = window.getSelection();
  if (!sel?.rangeCount) return;
  const range = sel.getRangeAt(0);
  range.deleteContents();
  range.insertNode(document.createTextNode(text));
  range.collapse(false);
  sel.removeAllRanges();
  sel.addRange(range);
  (e.target as HTMLElement)?.dispatchEvent(
    new Event("input", { bubbles: true }),
  );
}

/**
 * Block file drops on contentEditable surfaces — same reasoning as the
 * paste handler: image drops corrupt the field with embedded markup.
 */
export function handlePlainTextDrop(e: DragEvent) {
  if (e.dataTransfer?.types.includes("Files")) {
    e.preventDefault();
  }
}
