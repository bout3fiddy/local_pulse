import { readFile } from "node:fs/promises";

import { type ResearchPayload, validateResearchPayload } from "./research-schema";

export async function readResearchPayload(pathOrDash: string): Promise<ResearchPayload> {
  const raw = pathOrDash === "-" ? await readStdin() : await readFile(pathOrDash, "utf8");

  let parsed: unknown;
  try {
    parsed = JSON.parse(raw);
  } catch {
    throw new Error("Research payload is not valid JSON.");
  }

  return validateResearchPayload(parsed);
}

async function readStdin(): Promise<string> {
  const chunks: string[] = [];
  const decoder = new TextDecoder();
  for await (const chunk of process.stdin) {
    chunks.push(decoder.decode(chunk as Uint8Array, { stream: true }));
  }
  const result = chunks.join("") + decoder.decode();
  if (!result.trim()) {
    throw new Error("No input received on stdin. Pipe a JSON research payload.");
  }
  return result;
}
