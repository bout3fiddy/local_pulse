import { toolRegistry } from '../src/tools/registry.js';

type InvalidSchema = {
  name: string;
  schemaType: string;
  looksLikeZod: boolean;
};

const invalid: InvalidSchema[] = [];

for (const tool of Object.values(toolRegistry)) {
  const schema = tool.schema as unknown;
  const schemaType = typeof schema;
  const looksLikeZod =
    schemaType === 'object' &&
    schema !== null &&
    (typeof (schema as { safeParse?: unknown }).safeParse === 'function' ||
      Boolean((schema as { _def?: unknown })._def));
  const isJsonSchema = schemaType === 'object' || schemaType === 'boolean';

  if (!isJsonSchema || looksLikeZod) {
    invalid.push({ name: tool.name, schemaType, looksLikeZod });
  }
}

if (invalid.length > 0) {
  console.error('Invalid tool schemas detected:', JSON.stringify(invalid, null, 2));
  process.exit(1);
}

console.log('Tool schemas are JSON Schema compatible.');
