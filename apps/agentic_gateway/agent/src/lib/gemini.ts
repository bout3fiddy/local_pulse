import { readFile } from 'node:fs/promises';
import { extname } from 'node:path';

import { GoogleGenAI } from '@google/genai';
import { z } from 'zod';

export type GeminiModelConfig = {
  apiKey: string;
  model: string;
};

export type GeminiClient = {
  client: GoogleGenAI;
  model: string;
};

export type GenerationOptions = {
  temperature?: number;
  maxOutputTokens?: number;
  responseMimeType?: string;
};

export function createGeminiClient(config: GeminiModelConfig): GeminiClient {
  const client = new GoogleGenAI({ apiKey: config.apiKey });
  return { client, model: config.model };
}

function extractText(response: any): string {
  if (!response) return '';
  if (typeof response.text === 'string') return response.text;
  if (typeof response.text === 'function') return response.text();
  if (response.response && typeof response.response.text === 'function') return response.response.text();

  const candidates = response.candidates ?? response.response?.candidates ?? [];
  if (Array.isArray(candidates) && candidates.length > 0) {
    const parts = candidates[0]?.content?.parts ?? [];
    if (Array.isArray(parts)) {
      return parts.map((p: any) => p?.text || '').join('');
    }
  }
  return '';
}

function mimeTypeFromPath(path: string): string {
  const ext = extname(path).toLowerCase();
  if (ext === '.png') return 'image/png';
  if (ext === '.webp') return 'image/webp';
  if (ext === '.gif') return 'image/gif';
  if (ext === '.tif' || ext === '.tiff') return 'image/tiff';
  if (ext === '.heic') return 'image/heic';
  if (ext === '.heif') return 'image/heif';
  return 'image/jpeg';
}

async function readImagePart(imagePath: string): Promise<{ inlineData: { data: string; mimeType: string } }> {
  const bytes = await readFile(imagePath);
  const base64 = bytes.toString('base64');
  return { inlineData: { data: base64, mimeType: mimeTypeFromPath(imagePath) } };
}

export async function generateText(
  client: GeminiClient,
  prompt: string,
  opts: GenerationOptions = {}
): Promise<string> {
  const response = await client.client.models.generateContent({
    model: client.model,
    contents: [
      {
        role: 'user',
        parts: [{ text: prompt }]
      }
    ],
    config: {
      temperature: opts.temperature,
      maxOutputTokens: opts.maxOutputTokens,
      responseMimeType: opts.responseMimeType
    }
  });

  return extractText(response).trim();
}

export async function generateTextWithImage(
  client: GeminiClient,
  prompt: string,
  imagePath: string,
  opts: GenerationOptions = {}
): Promise<string> {
  const imagePart = await readImagePart(imagePath);
  const response = await client.client.models.generateContent({
    model: client.model,
    contents: [
      {
        role: 'user',
        parts: [{ text: prompt }, imagePart]
      }
    ],
    config: {
      temperature: opts.temperature,
      maxOutputTokens: opts.maxOutputTokens,
      responseMimeType: opts.responseMimeType
    }
  });

  return extractText(response).trim();
}

export async function generateJson<T>(
  client: GeminiClient,
  prompt: string,
  schema: z.ZodSchema<T>,
  opts: GenerationOptions = {}
): Promise<T> {
  let lastError: Error | null = null;
  for (let attempt = 0; attempt < 3; attempt += 1) {
    const text = await generateText(client, prompt, { ...opts, responseMimeType: 'application/json' });
    try {
      const parsed = JSON.parse(text);
      return schema.parse(parsed);
    } catch (err: any) {
      lastError = err instanceof Error ? err : new Error(String(err));
    }
  }
  throw lastError ?? new Error('Failed to parse JSON from Gemini response');
}

export async function generateJsonWithImage<T>(
  client: GeminiClient,
  prompt: string,
  imagePath: string,
  schema: z.ZodSchema<T>,
  opts: GenerationOptions = {}
): Promise<T> {
  let lastError: Error | null = null;
  for (let attempt = 0; attempt < 3; attempt += 1) {
    const text = await generateTextWithImage(client, prompt, imagePath, {
      ...opts,
      responseMimeType: 'application/json'
    });
    try {
      const parsed = JSON.parse(text);
      return schema.parse(parsed);
    } catch (err: any) {
      lastError = err instanceof Error ? err : new Error(String(err));
    }
  }
  throw lastError ?? new Error('Failed to parse JSON from Gemini response');
}
