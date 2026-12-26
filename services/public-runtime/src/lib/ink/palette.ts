import type { Theme } from '@/lib/theme';

/** Pigments for the hand-drawn canal. `paper` and `yel` mirror design tokens (see pen.test.ts). */
export interface InkPalette {
  light: boolean;
  paper: string;
  ink: string;
  yel: string;
  coral: string;
  teal: string;
  ochre: string;
  storm: string;
  rain: string;
  /** Opacity of a wash, of the far roofline, of the near gables and of the water. */
  wa: number;
  far: number;
  mid: number;
  deep: number;
}

export const INK_PALETTES: Record<Theme, InkPalette> = {
  dark: {
    light: false,
    paper: '#121210',
    ink: '#f1ebdf',
    yel: '#ffd21f',
    coral: '#f4705a',
    teal: '#3f9ca4',
    ochre: '#c98f3d',
    storm: '#66757f',
    rain: '#8fd0da',
    wa: 0.86,
    far: 0.42,
    mid: 0.74,
    deep: 0.24,
  },
  light: {
    light: true,
    paper: '#f6f6f3',
    ink: '#2c2a27',
    yel: '#ffd21f',
    coral: '#f0735c',
    teal: '#74bcbd',
    ochre: '#dfa954',
    storm: '#98a4ab',
    rain: '#3f8f98',
    wa: 0.82,
    far: 0.36,
    mid: 0.7,
    deep: 0.4,
  },
};

/** Colours that stay put in both themes: eye whites, pupils, feathers and skin. */
export const EYE = '#fffaf0';
export const PUPIL = '#161513';
export const FEATHER = '#fffaf0';
export const SKIN = ['#eeb18a', '#c98358', '#8f5a3c', '#f3c3a0', '#dc9c70'];
