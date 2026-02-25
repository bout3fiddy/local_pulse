export interface ParsedDocument {
  main: string;
  entities: Array<{ name: string; content: string }>;
}

export interface EmbedMatch {
  type: 'spotify' | 'youtube' | 'soundcloud' | 'bandcamp';
  match: RegExpMatchArray;
}
