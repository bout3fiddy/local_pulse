export const WORLD_MAP_VIEWBOX = {
  width: 1000,
  height: 520,
} as const;

const COUNTRY_COORDINATES: Record<string, { x: number; y: number }> = {
  'united states': { x: 215, y: 230 },
  'canada': { x: 190, y: 160 },
  'mexico': { x: 215, y: 300 },
  'brazil': { x: 340, y: 360 },
  'argentina': { x: 360, y: 450 },
  'united kingdom': { x: 505, y: 185 },
  'ireland': { x: 485, y: 190 },
  'france': { x: 535, y: 220 },
  'germany': { x: 555, y: 205 },
  'spain': { x: 515, y: 255 },
  'italy': { x: 570, y: 255 },
  'netherlands': { x: 545, y: 190 },
  'sweden': { x: 565, y: 155 },
  'norway': { x: 545, y: 150 },
  'poland': { x: 585, y: 205 },
  'russia': { x: 690, y: 150 },
  'turkey': { x: 610, y: 265 },
  'egypt': { x: 600, y: 300 },
  'nigeria': { x: 555, y: 340 },
  'south africa': { x: 610, y: 440 },
  'india': { x: 720, y: 300 },
  'china': { x: 780, y: 230 },
  'japan': { x: 860, y: 220 },
  'south korea': { x: 840, y: 230 },
  'indonesia': { x: 790, y: 360 },
  'australia': { x: 860, y: 420 },
  'new zealand': { x: 930, y: 450 },
};

const COUNTRY_ALIASES: Record<string, string> = {
  'united states of america': 'united states',
  'usa': 'united states',
  'u.s.a': 'united states',
  'u.s.': 'united states',
  'uk': 'united kingdom',
  'u.k.': 'united kingdom',
  'england': 'united kingdom',
  'scotland': 'united kingdom',
  'wales': 'united kingdom',
};

function normalizeCountryKey(country: string): string {
  return country.toLowerCase().replace(/[^a-z\s]/g, '').trim();
}

export function getCountryCoordinate(country: string): { x: number; y: number } | null {
  const normalized = normalizeCountryKey(country);
  const alias = COUNTRY_ALIASES[normalized] ?? normalized;
  return COUNTRY_COORDINATES[alias] ?? null;
}
