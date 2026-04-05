import type { JSX } from 'solid-js';

export function MockModalHeader(props: { title: string; onClose: () => void }) {
  return (
    <div class="flex items-center justify-between mb-4">
      <h2>{props.title}</h2>
      <button type="button" onClick={props.onClose} aria-label="Close" />
    </div>
  );
}

export function MockModalShell(props: {
  open: boolean;
  children: JSX.Element;
  contentClass?: string;
}) {
  return (
    <div
      data-testid="modal-shell"
      data-open={props.open}
      data-content-class={props.contentClass}
    >
      {props.children}
    </div>
  );
}
