import { existsSync } from 'fs';
import { resolve } from 'path';

const DESIGN_SYSTEM_CANDIDATES = [
  resolve(__dirname, '../../libs/web/design-system'),
  resolve(__dirname, '../design-system'),
];

export const designSystemRoot =
  DESIGN_SYSTEM_CANDIDATES.find((candidate) => existsSync(resolve(candidate, 'components'))) ??
  DESIGN_SYSTEM_CANDIDATES[DESIGN_SYSTEM_CANDIDATES.length - 1];
