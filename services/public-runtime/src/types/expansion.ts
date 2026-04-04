export type ExpansionSource = 'grid' | 'featured';

interface ExpansionAnchorRect {
  top: number;
  left: number;
  width: number;
  height: number;
}

interface ExpansionAnchor {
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
