import { generateText } from 'ai';

import { loadCompilerPrompt } from '../lib/prompts.js';

export async function compilePulseScript(opts: {
  model: any;
  context: any;
}): Promise<string> {
  const compilerPrompt = await loadCompilerPrompt();

  const prompt =
    compilerPrompt +
    '\n\n---\n\n' +
    'INPUT_DATA (JSON):\n' +
    JSON.stringify(opts.context, null, 2);

  const { text } = await generateText({
    model: opts.model,
    prompt
  });

  return text.trim();
}
