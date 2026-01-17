import type { JSX } from 'solid-js';

interface PanelMessageProps {
  title: string;
  message: string;
  tone?: 'info' | 'warn' | 'error';
  action?: JSX.Element;
}

export default function PanelMessage(props: PanelMessageProps) {
  const toneClass = () => {
    if (props.tone === 'warn') return 'panel-message--warn';
    if (props.tone === 'error') return 'panel-message--error';
    return 'panel-message--info';
  };

  return (
    <div class={`panel-message ${toneClass()}`}>
      <div class="panel-message__title">{props.title}</div>
      <div class="panel-message__body">{props.message}</div>
      {props.action && <div class="panel-message__action">{props.action}</div>}
    </div>
  );
}
