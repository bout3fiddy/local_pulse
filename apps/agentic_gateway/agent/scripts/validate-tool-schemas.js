import { toolRegistry } from '../src/tools/registry.js';

const invalid = [];

for (const tool of Object.values(toolRegistry)) {
  const schema = tool.schema;
  const schemaType = typeof schema;
  const isJsonSchema = schemaType === 'object' || schemaType === 'boolean';
  const looksLikeZod =
    schemaType === 'object' && (typeof schema.safeParse === 'function' || schema._def);

  if (!isJsonSchema || looksLikeZod) {
    invalid.push({ name: tool.name, schemaType, looksLikeZod });
  }
}

if (invalid.length > 0) {
  console.error('Invalid tool schemas detected:', JSON.stringify(invalid, null, 2));
  process.exit(1);
}

console.log('Tool schemas are JSON Schema compatible.');
