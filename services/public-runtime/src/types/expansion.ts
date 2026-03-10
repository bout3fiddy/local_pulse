export type ExpansionSource = 'grid' | 'featured';

export interface ExpansionAnchorRect {
  top: number;
  left: number;
  width: number;
  height: number;
}

export interface ExpansionAnchor {
  posterId: string;
  source: ExpansionSource;
  rect: ExpansionAnchorRect;
  radiusPx: number;
}

export interface ExpansionOpenOptions {
  source?: ExpansionSource;
  anchor?: ExpansionAnchor | null;
  anchorEl?: HTMLElement | null;
}

export interface ExpansionState {
  expandedEvent: () => import('./event').EventSummary | null;
  expansionSource: () => ExpansionSource | null;
  expansionAnchor: () => ExpansionAnchor | null;
  closing: () => boolean;
}
