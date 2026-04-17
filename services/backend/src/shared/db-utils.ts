/**
 * Database utility helpers. Port of `shared/db_utils.py`.
 */

function maskUrl(url: string): string {
  if (url.includes("://") && url.includes("@")) {
    const [protocol, rest] = url.split("://", 2) as [string, string];
    const [userPass, hostDb] = rest.split("@", 2) as [string, string];
    if (userPass.includes(":")) {
      const user = userPass.split(":")[0];
      return `${protocol}://${user}:***@${hostDb}`;
    }
  }
  return url;
}

/** Return a redacted database URL safe for logging. */
export function maskDatabaseUrl(url: string | null | undefined): string {
  if (!url) {
    return "";
  }
  return maskUrl(url);
}
