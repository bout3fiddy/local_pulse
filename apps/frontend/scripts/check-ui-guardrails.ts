import { readdir, readFile } from 'node:fs/promises';
import { extname, join, relative } from 'node:path';

const SOURCE_DIR = join(process.cwd(), 'src');
const CSS_EXTENSIONS = new Set(['.css']);
const CODE_EXTENSIONS = new Set(['.ts', '.tsx']);
const TEST_FILE_REGEX = /\.test\.(ts|tsx)$/;
const DIALOG_IMPORT = '@kobalte/core/dialog';
const ALLOWED_DIALOG_IMPORTS = new Set([
  'components/ui/ModalShell.tsx',
  'components/ui/BaseModal.tsx',
  'components/ui/ConfirmDialog.tsx',
  'components/UploadModal/UploadModalHeader.tsx',
]);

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

async function main() {
  const files = await walk(SOURCE_DIR);
  const importantIssues: string[] = [];
  const dialogIssues: string[] = [];
  const anchorIssues: string[] = [];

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
    }
  }

  if (importantIssues.length === 0 && dialogIssues.length === 0 && anchorIssues.length === 0) {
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

  process.exitCode = 1;
}

main().catch((error) => {
  console.error('UI guardrails check failed.');
  console.error(error);
  process.exitCode = 1;
});
