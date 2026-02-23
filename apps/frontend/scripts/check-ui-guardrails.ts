import { constants } from 'node:fs';
import { access, readdir, readFile } from 'node:fs/promises';
import { extname, join, relative } from 'node:path';

const PROJECT_ROOT = process.cwd();
const SOURCE_DIR = join(process.cwd(), 'src');
const CSS_EXTENSIONS = new Set(['.css']);
const CODE_EXTENSIONS = new Set(['.ts', '.tsx']);
const TEST_FILE_REGEX = /\.test\.(ts|tsx)$/;
const DIALOG_IMPORT = '@kobalte/core/dialog';
const ALLOWED_DIALOG_IMPORTS = new Set([
  'components/ui/ModalShell.tsx',
  'components/ui/ConfirmDialog.tsx',
  'components/UploadModal/UploadModalHeader.tsx',
]);
const FORBIDDEN_FILE_PATHS = [
  'src/components/ui/Badge.tsx',
  'src/components/ui/IconButton.tsx',
  'src/components/ui/StatusBadge.tsx',
  'src/components/ui/ToastContainer.tsx',
  'src/components/ui/BaseModal.tsx',
  'src/styles/design-system/components/_auth.css',
  'src/styles/design-system/components/_autocomplete.css',
  'src/styles/design-system/components/_profile-menu.css',
  'src/styles/design-system/components/_consent-modal.css',
  'src/styles/design-system/components/_consent-banner.css',
  'src/styles/design-system/components/_modal-shell.css',
  'src/styles/design-system/components/_search-modal.css',
  'src/styles/design-system/components/_onboarding-modal.css',
  'src/styles/design-system/components/_avatar-crop-modal.css',
  'src/styles/design-system/components/_city-context-chips.css',
  'src/styles/design-system/components/_date-badge.css',
  'src/styles/design-system/components/_event-expansion.css',
  'src/styles/design-system/components/_featured-carousel.css',
  'src/styles/design-system/components/_filter-chip-track.css',
  'src/styles/design-system/components/_footer.css',
  'src/styles/design-system/components/_landing-hero.css',
  'src/styles/design-system/components/_poster-surfaces.css',
  'src/styles/design-system/components/_pulse-script-rendered.css',
  'src/styles/design-system/components/_search-intent-chips.css',
  'src/styles/design-system/components/_search-results.css',
  'src/styles/design-system/components/_site-header.css',
  'src/styles/design-system/views/_legal.css',
  'src/styles-solidui.css',
] as const;
const FORBIDDEN_IMPORT_SNIPPETS = [
  '@/components/ui/Badge',
  '@/components/ui/IconButton',
  '@/components/ui/StatusBadge',
  '@/components/ui/ToastContainer',
  '@/components/ui/BaseModal',
  './Badge',
  './IconButton',
  './StatusBadge',
  './ToastContainer',
  './BaseModal',
  '@/components/solidui/',
  'styles-solidui.css',
] as const;

async function walk(dir: string): Promise<string[]> {
  const entries = await readdir(dir, { withFileTypes: true });
  const files: string[] = [];
  for (const entry of entries) {
    const fullPath = join(dir, entry.name);
    if (entry.isDirectory()) {
      files.push(...(await walk(fullPath)));
      continue;
    }
    if (entry.isFile()) {
      files.push(fullPath);
    }
  }
  return files;
}

function normalizeRelativePath(filePath: string): string {
  return relative(SOURCE_DIR, filePath).split('\\').join('/');
}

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

function findAnchorWrappedButton(content: string): boolean {
  const anchorRegex = /<a\b[^>]*>([\s\S]*?)<\/a>/g;
  for (const match of content.matchAll(anchorRegex)) {
    const inner = match[1] ?? '';
    if (inner.includes('<Button')) {
      return true;
    }
  }
  return false;
}

async function findExistingForbiddenFiles(): Promise<string[]> {
  const existing: string[] = [];
  await Promise.all(
    FORBIDDEN_FILE_PATHS.map(async (path) => {
      const fullPath = join(PROJECT_ROOT, path);
      try {
        await access(fullPath, constants.F_OK);
        existing.push(path);
      } catch {
        // Expected for retired files.
      }
    }),
  );
  return existing;
}

async function main() {
  const files = await walk(SOURCE_DIR);
  const importantIssues: string[] = [];
  const dialogIssues: string[] = [];
  const anchorIssues: string[] = [];
  const forbiddenImportIssues: string[] = [];

  for (const file of files) {
    const extension = extname(file);
    const relPath = normalizeRelativePath(file);

    if (CSS_EXTENSIONS.has(extension)) {
      const content = await readFile(file, 'utf8');
      const importantLines = findImportantLines(content);
      if (importantLines.length > 0) {
        importantIssues.push(`${relPath}:${importantLines.join(',')}`);
      }
      continue;
    }

    if (CODE_EXTENSIONS.has(extension)) {
      if (TEST_FILE_REGEX.test(file)) continue;

      const content = await readFile(file, 'utf8');
      if (content.includes(DIALOG_IMPORT) && !ALLOWED_DIALOG_IMPORTS.has(relPath)) {
        dialogIssues.push(relPath);
      }

      if (findAnchorWrappedButton(content)) {
        anchorIssues.push(relPath);
      }

      for (const snippet of FORBIDDEN_IMPORT_SNIPPETS) {
        if (content.includes(snippet)) {
          forbiddenImportIssues.push(`${relPath}: ${snippet}`);
        }
      }
    }
  }

  const forbiddenFiles = await findExistingForbiddenFiles();
  if (
    importantIssues.length === 0 &&
    dialogIssues.length === 0 &&
    anchorIssues.length === 0 &&
    forbiddenImportIssues.length === 0 &&
    forbiddenFiles.length === 0
  ) {
    console.log('UI guardrails check passed.');
    return;
  }

  if (importantIssues.length > 0) {
    console.error('Disallowed !important usage found:');
    importantIssues.forEach((issue) => console.error(`- ${issue}`));
  }

  if (dialogIssues.length > 0) {
    console.error('Disallowed @kobalte/core/dialog imports found:');
    dialogIssues.forEach((issue) => console.error(`- ${issue}`));
  }

  if (anchorIssues.length > 0) {
    console.error('Anchor-wrapped Button usage found:');
    anchorIssues.forEach((issue) => console.error(`- ${issue}`));
  }

  if (forbiddenImportIssues.length > 0) {
    console.error('Forbidden legacy import snippets found:');
    forbiddenImportIssues.forEach((issue) => console.error(`- ${issue}`));
  }

  if (forbiddenFiles.length > 0) {
    console.error('Forbidden retired files were reintroduced:');
    forbiddenFiles.forEach((path) => console.error(`- ${path}`));
  }

  process.exitCode = 1;
}

main().catch((error) => {
  console.error('UI guardrails check failed.');
  console.error(error);
  process.exitCode = 1;
});
