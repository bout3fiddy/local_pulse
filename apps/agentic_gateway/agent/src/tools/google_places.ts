export type GooglePlace = {
  id?: string; // place_id
  displayName?: string;
  formattedAddress?: string;
  googleMapsUri?: string;
  websiteUri?: string;
};

export async function googlePlacesSearchText(
  apiKey: string,
  textQuery: string,
  opts: { regionCode?: string; languageCode?: string; pageSize?: number; timeoutMs?: number } = {}
): Promise<GooglePlace[]> {
  const url = 'https://places.googleapis.com/v1/places:searchText';
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    'X-Goog-Api-Key': apiKey,
    // Keep this tiny to reduce latency/cost and be deterministic.
    'X-Goog-FieldMask': 'places.id,places.displayName,places.formattedAddress,places.googleMapsUri,places.websiteUri'
  };

  const body: any = {
    textQuery,
    languageCode: opts.languageCode ?? 'en',
    regionCode: opts.regionCode ?? 'NL',
    pageSize: opts.pageSize ?? 5
  };

  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), opts.timeoutMs ?? 12_000);
  let resp: Response;
  try {
    resp = await fetch(url, {
      method: 'POST',
      headers,
      body: JSON.stringify(body),
      signal: controller.signal
    });
  } finally {
    clearTimeout(timeout);
  }

  if (!resp.ok) {
    const text = await resp.text().catch(() => '');
    throw new Error(`Google Places searchText failed: ${resp.status} ${resp.statusText} :: ${text.slice(0, 400)}`);
  }

  const json: any = await resp.json();
  const places: any[] = Array.isArray(json?.places) ? json.places : [];

  return places.map((p: any) => {
    const displayName = p?.displayName?.text ?? p?.displayName;
    return {
      id: p?.id,
      displayName,
      formattedAddress: p?.formattedAddress,
      googleMapsUri: p?.googleMapsUri,
      websiteUri: p?.websiteUri
    } as GooglePlace;
  });
}
