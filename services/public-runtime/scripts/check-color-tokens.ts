import { scanColorTokens, scanTokenDrift, type DriftViolation } from './colorTokenGuardrails';

function formatViolation(violation: DriftViolation): string {
  return `  ${violation.file}:${violation.line}:${violation.column}  [${violation.rule}]
    ${violation.snippet}
    → ${violation.suggestion}`;
}

async function main(): Promise<void> {
  const { missing } = await scanColorTokens();
  const drift = await scanTokenDrift();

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
