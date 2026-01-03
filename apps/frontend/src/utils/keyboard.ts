export function isActivationKey(event: KeyboardEvent): boolean {
  return event.key === 'Enter' || event.key === ' ';
}

export function isInteractiveElement(target: HTMLElement | null): boolean {
  return Boolean(target?.closest('button, a, input, textarea, select'));
}
