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
  anchorEl?: HTMLElement | null;
}
