export type ParamValue = string | number | boolean | null | undefined;
export type ParamRecord = Record<string, ParamValue>;

export function objectToSearchParams<T extends ParamRecord>(obj: T): URLSearchParams {
  const params = new URLSearchParams();
  
  for (const [key, value] of Object.entries(obj)) {
    if (value !== null && value !== undefined && value !== '') {
      params.set(key, String(value));
    }
  }
  
  return params;
}

export function objectToQueryString<T extends ParamRecord>(obj: T): string {
  const params = objectToSearchParams(obj);
  const queryString = params.toString();
  return queryString ? `?${queryString}` : '';
}

export function objectToParams<T extends ParamRecord>(obj: T): Record<string, string> {
  const result: Record<string, string> = {};
  
  for (const [key, value] of Object.entries(obj)) {
    if (value !== null && value !== undefined && value !== '') {
      result[key] = String(value);
    }
  }
  
  return result;
}
