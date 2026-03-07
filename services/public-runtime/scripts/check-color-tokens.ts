import { scanColorTokens } from './colorTokenGuardrails';

async function main(): Promise<void> {
  const { missing } = await scanColorTokens();

  if (missing.length > 0) {
    console.error('Missing CSS color tokens:');
    missing.forEach((token) => console.error(`- ${token}`));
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
