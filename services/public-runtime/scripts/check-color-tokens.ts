import { scanColorTokens, scanTokenDrift, type DriftViolation } from './colorTokenGuardrails';
import { checkCriticalParity } from './criticalParity';

function formatViolation(violation: DriftViolation): string {
  return `  ${violation.file}:${violation.line}:${violation.column}  [${violation.rule}]
    ${violation.snippet}
    → ${violation.suggestion}`;
}

async function main(): Promise<void> {
  const [{ missing }, drift, parityIssues] = await Promise.all([
    scanColorTokens(),
    scanTokenDrift(),
    checkCriticalParity(),
  ]);

  let failed = false;

  if (missing.length > 0) {
    console.error('Missing CSS color tokens (used but not defined):');
    missing.forEach((token) => console.error(`- ${token}`));
    failed = true;
  }

  if (drift.length > 0) {
    if (failed) console.error('');
    console.error(
      `Design-system drift: ${drift.length} literal(s) duplicate an existing token.`,
    );
    console.error(
      'See services/public-runtime/src/design-system/AGENTS.md → Token discipline.',
    );
    console.error('');
    const byRule = new Map<string, DriftViolation[]>();
    for (const violation of drift) {
      const bucket = byRule.get(violation.rule) ?? [];
      bucket.push(violation);
      byRule.set(violation.rule, bucket);
    }
    for (const [rule, violations] of byRule) {
      console.error(`[${rule}] — ${violations.length} occurrence(s)`);
      violations.forEach((violation) => {
        console.error(formatViolation(violation));
      });
      console.error('');
    }
    failed = true;
  }

  if (parityIssues.length > 0) {
    if (failed) console.error('');
    console.error(
      `Critical CSS parity: ${parityIssues.length} token(s) drift between critical.css and tokens/index.css.`,
    );
    console.error(
      'Keep every token duplicated in critical.css byte-identical to its canonical definition in tokens/index.css.',
    );
    console.error('');
    for (const issue of parityIssues) {
      if (issue.kind === 'missing-in-canonical') {
        console.error(
          `  ${issue.token}  — critical.css has "${issue.critical}" but tokens/index.css does not define this token.`,
        );
      } else {
        console.error(
          `  ${issue.token}  — tokens/index.css: "${issue.canonical}"  !=  critical.css: "${issue.critical}"`,
        );
      }
    }
    failed = true;
  }

  if (failed) {
    process.exitCode = 1;
    return;
  }

  console.log('CSS color token check passed.');
}

main().catch((error) => {
  console.error('CSS color token check failed.');
  console.error(error);
  process.exitCode = 1;
});
