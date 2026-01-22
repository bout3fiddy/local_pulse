import { createClaudeCode } from 'ai-sdk-provider-claude-code';

export function makeClaudeModel(modelId: string) {
  const claudeCode = createClaudeCode({
    // We orchestrate deterministically in code; keep Claude as a reasoning+generation engine.
    permissionMode: 'bypassPermissions',
    disallowedTools: ['Bash', 'Write', 'Edit']
  });
  return claudeCode(modelId);
}
