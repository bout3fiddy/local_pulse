import { readFile } from 'node:fs/promises';
import { extname, join } from 'node:path';
import { pathExists, toPosixRelativePath, walkFiles } from './fsUtils';
import {
  FRONTEND_SOURCE_DIR,
  PROJECT_ROOT,
  SHARED_DESIGN_SYSTEM_STYLES_DIR,
} from './scriptPaths';

const CSS_EXTENSIONS = new Set(['.css']);
const CODE_EXTENSIONS = new Set(['.ts', '.tsx']);
const TEST_FILE_REGEX = /\.test\.(ts|tsx)$/;
const DIALOG_IMPORT = '@kobalte/core/dialog';

export const ALLOWED_DIALOG_IMPORTS = new Set([
  'components/ui/ModalShell.tsx',
  'components/ui/ConfirmDialog.tsx',
  'components/UploadModal/UploadModalHeader.tsx',
]);

export const FORBIDDEN_PATHS = [
  'src/styles.css',
  'src/styles-solidui.css',
  'src/styles/design-system/components',
  'src/styles/design-system/views',
] as const;

export const FORBIDDEN_IMPORT_SNIPPETS = [
  '@/components/ui/IconButton',
  '@/components/ui/ToastContainer',
  '@/components/ui/BaseModal',
  './IconButton',
  './ToastContainer',
  './BaseModal',
  '@/components/solidui/',
  'styles-solidui.css',
] as const;

export type UiGuardrailIssues = {
  anchorIssues: string[];
  dialogIssues: string[];
  forbiddenImportIssues: string[];
  forbiddenPathIssues: string[];
  importantIssues: string[];
};

type UiGuardrailConfig = {
  projectRoot: string;
  sourceDir: string;
  sharedStylesDir: string;
};

function findImportantLines(content: string): number[] {
  const lines = content.split('\n');
  const matches: number[] = [];

  lines.forEach((line, index) => {
    if (line.includes('!important')) {
      matches.push(index + 1);
    }
  });

  return matches;
}

export function hasAnchorWrappedButton(content: string): boolean {
  const anchorRegex = /<a\b[^>]*>([\s\S]*?)<\/a>/g;
  for (const match of content.matchAll(anchorRegex)) {
    const inner = match[1] ?? '';
    if (inner.includes('<Button')) {
      return true;
    }
  }
  return false;
}

async function findExistingForbiddenPaths(
  projectRoot: string,
  forbiddenPaths: readonly string[],
): Promise<string[]> {
  const existing = await Promise.all(
    forbiddenPaths.map(async (relativePath) => {
      const fullPath = join(projectRoot, relativePath);
      return (await pathExists(fullPath)) ? relativePath : null;
    }),
  );

  return existing.filter((path): path is string => path !== null);
}

export async function scanUiGuardrails(
  config: Partial<UiGuardrailConfig> = {},
): Promise<UiGuardrailIssues> {
  const projectRoot = config.projectRoot ?? PROJECT_ROOT;
  const sourceDir = config.sourceDir ?? FRONTEND_SOURCE_DIR;
  const sharedStylesDir = config.sharedStylesDir ?? SHARED_DESIGN_SYSTEM_STYLES_DIR;
  const cssFiles = (
    await Promise.all([walkFiles(sourceDir), walkFiles(sharedStylesDir)])
  ).flat();
  const codeFiles = await walkFiles(sourceDir);

  const importantIssues: string[] = [];
  const dialogIssues: string[] = [];
  const anchorIssues: string[] = [];
  const forbiddenImportIssues: string[] = [];

  for (const file of cssFiles) {
    if (!CSS_EXTENSIONS.has(extname(file))) {
      continue;
    }

    const content = await readFile(file, 'utf8');
    const importantLines = findImportantLines(content);
    if (importantLines.length > 0) {
      importantIssues.push(
        `${toPosixRelativePath(projectRoot, file)}:${importantLines.join(',')}`,
      );
    }
  }

  for (const file of codeFiles) {
    const extension = extname(file);
    if (!CODE_EXTENSIONS.has(extension) || TEST_FILE_REGEX.test(file)) {
      continue;
    }

    const content = await readFile(file, 'utf8');
    const srcRelativePath = toPosixRelativePath(sourceDir, file);
    const projectRelativePath = toPosixRelativePath(projectRoot, file);

    if (content.includes(DIALOG_IMPORT) && !ALLOWED_DIALOG_IMPORTS.has(srcRelativePath)) {
      dialogIssues.push(srcRelativePath);
    }

    if (hasAnchorWrappedButton(content)) {
      anchorIssues.push(projectRelativePath);
    }

    for (const snippet of FORBIDDEN_IMPORT_SNIPPETS) {
      if (content.includes(snippet)) {
        forbiddenImportIssues.push(`${projectRelativePath}: ${snippet}`);
      }
    }
  }

  return {
    anchorIssues,
    dialogIssues,
    forbiddenImportIssues,
    forbiddenPathIssues: await findExistingForbiddenPaths(projectRoot, FORBIDDEN_PATHS),
    importantIssues,
  };
}
