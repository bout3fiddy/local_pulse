import { generateText } from 'ai';

import { loadCompilerPrompt } from '../lib/prompts.js';

export async function fixPulseScript(opts: {
  model: any;
  currentScript: string;
  validationErrors: string[];
  context: any;
}): Promise<string> {
  const compilerPrompt = await loadCompilerPrompt();

  const promptLines: string[] = [];
  promptLines.push('You previously generated a pulse script, but it failed deterministic validation.');
  promptLines.push('Your job: output a corrected script that passes validation.');
  promptLines.push('Do NOT add commentary. Output ONLY the corrected markdown pulse script.');
  promptLines.push('---');
  promptLines.push('VALIDATION_ERRORS:');
  promptLines.push(JSON.stringify(opts.validationErrors, null, 2));
  promptLines.push('---');
  promptLines.push('CURRENT_SCRIPT:');
  promptLines.push(opts.currentScript);
  promptLines.push('---');
  promptLines.push('CONTEXT_JSON:');
  promptLines.push(JSON.stringify(opts.context, null, 2));
  promptLines.push('---');
  promptLines.push('RE-READ THE COMPILER SPEC BELOW AND FIX THE SCRIPT ACCORDINGLY:');

  const prompt = compilerPrompt + '\n\n' + promptLines.join('\n');

  const { text } = await generateText({
    model: opts.model,
    prompt
  });

  return text.trim();
}
