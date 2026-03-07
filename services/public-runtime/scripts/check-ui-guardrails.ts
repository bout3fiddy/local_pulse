import { scanUiGuardrails } from './uiGuardrails';

async function main(): Promise<void> {
  const {
    importantIssues,
    dialogIssues,
    anchorIssues,
    forbiddenImportIssues,
    forbiddenPathIssues,
  } = await scanUiGuardrails();

  if (
    importantIssues.length === 0 &&
    dialogIssues.length === 0 &&
    anchorIssues.length === 0 &&
    forbiddenImportIssues.length === 0 &&
    forbiddenPathIssues.length === 0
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

  if (forbiddenPathIssues.length > 0) {
    console.error('Forbidden frontend-local style copy paths found:');
    forbiddenPathIssues.forEach((issue) => console.error(`- ${issue}`));
  }

  process.exitCode = 1;
}

main().catch((error) => {
  console.error('UI guardrails check failed.');
  console.error(error);
  process.exitCode = 1;
});
