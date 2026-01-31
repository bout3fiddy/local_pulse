import { readFile, writeFile } from 'node:fs/promises';
import { join } from 'node:path';

const completionsPath = join(
  process.cwd(),
  'node_modules',
  '@mariozechner',
  'pi-ai',
  'dist',
  'providers',
  'openai-completions.js'
);
const modelsPath = join(
  process.cwd(),
  'node_modules',
  '@mariozechner',
  'pi-ai',
  'dist',
  'models.generated.js'
);

const legacyInjection = `if (model.provider === "openrouter" && model.reasoning && assistantMsg.tool_calls && assistantMsg.reasoning_content === undefined) {\n                    assistantMsg.reasoning_content = "";\n                }\n`;
const toolCallInjection = `if (reasoningEnabled && isOpenRouter && assistantMsg.reasoning_content === undefined) {\n                    assistantMsg.reasoning_content = "";\n                }\n`;

async function run() {
  let source;
  try {
    source = await readFile(completionsPath, 'utf-8');
  } catch (error) {
    console.error(`[patch-pi-ai] Unable to read ${completionsPath}:`, error?.message || error);
    process.exit(1);
  }

  let updated = source;
  if (updated.includes('const messages = convertMessages(model, context, compat);')) {
    updated = updated.replace(
      'const messages = convertMessages(model, context, compat);',
      'const reasoningEnabled = Boolean(options?.reasoningEffort);\n    const messages = convertMessages(model, context, compat, reasoningEnabled);'
    );
  }

  if (updated.includes('export function convertMessages(model, context, compat) {')) {
    updated = updated.replace(
      'export function convertMessages(model, context, compat) {',
      'export function convertMessages(model, context, compat, reasoningEnabled = false) {'
    );
  }

  if (!updated.includes('const isOpenRouter = model.provider === "openrouter";')) {
    updated = updated.replace(
      'export function convertMessages(model, context, compat, reasoningEnabled = false) {\n    const params = [];',
      'export function convertMessages(model, context, compat, reasoningEnabled = false) {\n    const params = [];\n    const isOpenRouter = model.provider === "openrouter";'
    );
  }

  const thinkingBlock = `const signature = nonEmptyThinkingBlocks[0].thinkingSignature;\n                    if (signature && signature.length > 0) {\n                        assistantMsg[signature] = nonEmptyThinkingBlocks.map((b) => b.thinking).join(\"\\n\");\n                    }`;
  if (updated.includes(thinkingBlock)) {
    updated = updated.replace(
      thinkingBlock,
      `const signature = nonEmptyThinkingBlocks[0].thinkingSignature;\n                    if (signature && signature.length > 0) {\n                        const thinkingText = nonEmptyThinkingBlocks.map((b) => b.thinking).join(\"\\n\");\n                        if (\n                            isOpenRouter &&\n                            (signature === \"reasoning\" || signature === \"reasoning_text\" || signature === \"reasoning_content\")\n                        ) {\n                            assistantMsg.reasoning_content = thinkingText;\n                        } else {\n                            assistantMsg[signature] = thinkingText;\n                        }\n                    }`
    );
  }

  if (updated.includes(legacyInjection)) {
    updated = updated.replace(legacyInjection, toolCallInjection);
  }

  if (!updated.includes(toolCallInjection.trim())) {
    const marker = `if (reasoningDetails.length > 0) {\n                    assistantMsg.reasoning_details = reasoningDetails;\n                }\n`;
    if (updated.includes(marker)) {
      updated = updated.replace(marker, `${marker}${toolCallInjection}`);
    }
  }

  if (updated !== source) {
    await writeFile(completionsPath, updated, 'utf-8');
    console.log('[patch-pi-ai] Patched openai-completions for Kimi K2.5 reasoning/tool calls.');
  } else {
    console.log('[patch-pi-ai] openai-completions already patched.');
  }

  let modelsSource;
  try {
    modelsSource = await readFile(modelsPath, 'utf-8');
  } catch (error) {
    console.error(`[patch-pi-ai] Unable to read ${modelsPath}:`, error?.message || error);
    process.exit(1);
  }

  if (!modelsSource.includes('moonshotai/kimi-k2.5')) {
    const insertAfter = '\"moonshotai/kimi-k2-thinking\"';
    const insertBefore = '\"nex-agi/deepseek-v3.1-nex-n1\"';
    const startIndex = modelsSource.indexOf(insertAfter);
    const insertIndex = modelsSource.indexOf(insertBefore, startIndex);
    if (startIndex === -1 || insertIndex === -1) {
      console.error('[patch-pi-ai] Unable to locate insertion point for kimi-k2.5 model.');
      process.exit(1);
    }
    const entry = `        \"moonshotai/kimi-k2.5\": {\n            id: \"moonshotai/kimi-k2.5\",\n            name: \"MoonshotAI: Kimi K2.5\",\n            api: \"openai-completions\",\n            provider: \"openrouter\",\n            baseUrl: \"https://openrouter.ai/api/v1\",\n            reasoning: true,\n            input: [\"text\", \"image\"],\n            cost: {\n                input: 0.6,\n                output: 3,\n                cacheRead: 0.09999999999999999,\n                cacheWrite: 0,\n            },\n            contextWindow: 262144,\n            maxTokens: 4096,\n        },\n`;
    const updatedModels =
      modelsSource.slice(0, insertIndex) + entry + modelsSource.slice(insertIndex);
    await writeFile(modelsPath, updatedModels, 'utf-8');
    console.log('[patch-pi-ai] Added moonshotai/kimi-k2.5 to model registry.');
  } else {
    console.log('[patch-pi-ai] moonshotai/kimi-k2.5 already present in model registry.');
  }
}

run().catch((error) => {
  console.error('[patch-pi-ai] Unexpected error:', error?.message || error);
  process.exit(1);
});
