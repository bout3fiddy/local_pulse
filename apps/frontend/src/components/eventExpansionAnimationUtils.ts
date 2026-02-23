import type { ExpansionAnchorRect } from '@/types/expansion';

export interface EventExpansionClipVars {
  top: number;
  right: number;
  bottom: number;
  left: number;
}

export const EVENT_EXPANSION_ANIMATION_MS = {
  openClip: 120,
  closeClip: 95,
  secondaryInDelay: 0,
  secondaryIn: 70,
  secondaryOut: 55,
  closeFade: 80,
} as const;

export function clampClipValue(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value));
}

export function computeClipVars(
  rect: ExpansionAnchorRect,
  viewportWidth: number,
  viewportHeight: number
): EventExpansionClipVars {
  const top = clampClipValue(rect.top, 0, viewportHeight);
  const left = clampClipValue(rect.left, 0, viewportWidth);
  const right = clampClipValue(viewportWidth - (rect.left + rect.width), 0, viewportWidth);
  const bottom = clampClipValue(viewportHeight - (rect.top + rect.height), 0, viewportHeight);
  return { top, right, bottom, left };
}

export function applyClipStyles(
  shellRef: HTMLDivElement | undefined,
  vars: EventExpansionClipVars,
  radiusPx: number,
  borderAlpha: number
) {
  if (!shellRef) return;
  shellRef.style.setProperty('--clip-top', `${vars.top}px`);
  shellRef.style.setProperty('--clip-right', `${vars.right}px`);
  shellRef.style.setProperty('--clip-bottom', `${vars.bottom}px`);
  shellRef.style.setProperty('--clip-left', `${vars.left}px`);
  shellRef.style.setProperty('--clip-radius', `${radiusPx}px`);
  shellRef.style.setProperty('--expansion-border-alpha', `${borderAlpha}`);
}

export function setSecondaryUiVisibility(
  elements: Array<HTMLElement | undefined>,
  visible: boolean
) {
  elements.filter(Boolean).forEach((element) => {
    const el = element as HTMLElement;
    if (visible) {
      el.style.removeProperty('opacity');
      el.style.removeProperty('transform');
      return;
    }
    el.style.opacity = '0';
    el.style.transform = 'translateY(10px)';
  });
}

export function setCloseButtonHiddenTransform(
  closeButtonRef: HTMLButtonElement | undefined,
  visible: boolean
) {
  if (!closeButtonRef) return;
  if (visible) {
    closeButtonRef.style.removeProperty('opacity');
    closeButtonRef.style.removeProperty('transform');
    return;
  }
  closeButtonRef.style.opacity = '0';
  closeButtonRef.style.transform = 'translateY(-6px)';
}
