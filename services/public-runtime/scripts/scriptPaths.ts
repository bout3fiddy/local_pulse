import { join, resolve } from 'node:path';

export const PROJECT_ROOT = process.cwd();
export const FRONTEND_SOURCE_DIR = join(PROJECT_ROOT, 'src');
export const SHARED_DESIGN_SYSTEM_ROOT = resolve(PROJECT_ROOT, '../../libs/web/design-system');
export const SHARED_DESIGN_SYSTEM_STYLES_DIR = join(SHARED_DESIGN_SYSTEM_ROOT, 'styles');
