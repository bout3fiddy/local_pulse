/**
 * SSRF-safe URL validation. Port of `shared/url_validator.py` +
 * `shared/boundary_validators.py`.
 *
 * Blocks RFC1918 private, 169.254.0.0/16 link-local, cloud metadata hosts
 * (AWS 169.254.169.254, GCP metadata.google.internal, Azure 169.254.169.254),
 * CGNAT 100.64.0.0/10, IPv6 loopback/link-local/ULA, and IPv4-mapped IPv6.
 */

import { isIPv4, isIPv6 } from "node:net";
import { lookup } from "node:dns/promises";

import { getSettings } from "../config/env";

export class URLValidationError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "URLValidationError";
  }
}

const ALLOWED_SCHEMES = new Set(["http:", "https:"]);

export const BLOCKED_HOSTNAMES: ReadonlySet<string> = new Set([
  "169.254.169.254",
  "169.254.170.2",
  "metadata.google.internal",
  "metadata.goog",
  "100.100.100.200",
  "kubernetes.default",
  "kubernetes.default.svc",
]);

// ---------------------------------------------------------------------------
// IPv4 / IPv6 CIDR helpers
// ---------------------------------------------------------------------------

interface Cidr {
  readonly networkBigInt: bigint;
  readonly prefix: number;
  readonly family: 4 | 6;
}

function ipv4ToBigInt(address: string): bigint {
  const parts = address.split(".");
  if (parts.length !== 4) {
    throw new Error(`Invalid IPv4 address: ${address}`);
  }
  let acc = 0n;
  for (const part of parts) {
    const value = Number(part);
    if (!Number.isInteger(value) || value < 0 || value > 255) {
      throw new Error(`Invalid IPv4 octet in: ${address}`);
    }
    acc = (acc << 8n) | BigInt(value);
  }
  return acc;
}

function ipv6ToBigInt(address: string): bigint {
  // Handle IPv4-mapped form ::ffff:a.b.c.d by converting the v4 portion.
  const lastColon = address.lastIndexOf(":");
  const lastPart = address.slice(lastColon + 1);
  let normalized = address;
  if (isIPv4(lastPart)) {
    const v4 = ipv4ToBigInt(lastPart);
    const high = Number((v4 >> 16n) & 0xffffn);
    const low = Number(v4 & 0xffffn);
    normalized =
      address.slice(0, lastColon + 1) +
      high.toString(16) +
      ":" +
      low.toString(16);
  }

  const doubleColonIdx = normalized.indexOf("::");
  let headParts: string[] = [];
  let tailParts: string[] = [];
  if (doubleColonIdx === -1) {
    headParts = normalized.split(":");
  } else {
    const headStr = normalized.slice(0, doubleColonIdx);
    const tailStr = normalized.slice(doubleColonIdx + 2);
    headParts = headStr ? headStr.split(":") : [];
    tailParts = tailStr ? tailStr.split(":") : [];
  }

  const totalKnown = headParts.length + tailParts.length;
  if (totalKnown > 8) {
    throw new Error(`Invalid IPv6 address: ${address}`);
  }
  const zeros = Array(8 - totalKnown).fill("0");
  const full = [...headParts, ...zeros, ...tailParts];
  if (full.length !== 8) {
    throw new Error(`Invalid IPv6 address: ${address}`);
  }
  let acc = 0n;
  for (const part of full) {
    const value = parseInt(part || "0", 16);
    if (Number.isNaN(value) || value < 0 || value > 0xffff) {
      throw new Error(`Invalid IPv6 segment in: ${address}`);
    }
    acc = (acc << 16n) | BigInt(value);
  }
  return acc;
}

function parseCidr(cidr: string): Cidr {
  const [addr, prefixStr] = cidr.split("/");
  const prefix = Number(prefixStr);
  if (!Number.isInteger(prefix) || prefix < 0) {
    throw new Error(`Invalid CIDR: ${cidr}`);
  }
  if (isIPv4(addr)) {
    const network = ipv4ToBigInt(addr);
    const mask = prefix === 0 ? 0n : (~0n << BigInt(32 - prefix)) & 0xffffffffn;
    return { networkBigInt: network & mask, prefix, family: 4 };
  }
  if (isIPv6(addr)) {
    const network = ipv6ToBigInt(addr);
    const mask =
      prefix === 0
        ? 0n
        : (~0n << BigInt(128 - prefix)) &
          ((1n << 128n) - 1n);
    return { networkBigInt: network & mask, prefix, family: 6 };
  }
  throw new Error(`Invalid CIDR address: ${cidr}`);
}

function ipMatchesCidr(ip: string, cidr: Cidr): boolean {
  if (cidr.family === 4) {
    if (!isIPv4(ip)) return false;
    const value = ipv4ToBigInt(ip);
    const mask =
      cidr.prefix === 0 ? 0n : (~0n << BigInt(32 - cidr.prefix)) & 0xffffffffn;
    return (value & mask) === cidr.networkBigInt;
  }
  if (!isIPv6(ip)) return false;
  const value = ipv6ToBigInt(ip);
  const mask =
    cidr.prefix === 0
      ? 0n
      : (~0n << BigInt(128 - cidr.prefix)) & ((1n << 128n) - 1n);
  return (value & mask) === cidr.networkBigInt;
}

export const BLOCKED_IP_NETWORKS: readonly Cidr[] = [
  "10.0.0.0/8",
  "172.16.0.0/12",
  "192.168.0.0/16",
  "127.0.0.0/8",
  "169.254.0.0/16",
  "100.64.0.0/10",
  "::1/128",
  "fe80::/10",
  "fc00::/7",
  "::ffff:0:0/96",
].map(parseCidr);

// ---------------------------------------------------------------------------
// Validation
// ---------------------------------------------------------------------------

export function isIpBlocked(ip: string): boolean {
  if (!isIPv4(ip) && !isIPv6(ip)) {
    return true; // treat unparseable as blocked
  }
  return BLOCKED_IP_NETWORKS.some((cidr) => ipMatchesCidr(ip, cidr));
}

function isLocalUrlsAllowed(allowLocalOverride?: boolean): boolean {
  const settings = getSettings();
  if (allowLocalOverride !== undefined) {
    if (!settings.dev.localMode && allowLocalOverride) {
      return false;
    }
    return allowLocalOverride;
  }
  if (!settings.dev.localMode) {
    return false;
  }
  return settings.dev.allowLocalUrls;
}

function allowLocalhostIp(ip: string, allowLocalUrls: boolean): boolean {
  return allowLocalUrls && ip.startsWith("127.");
}

async function resolveHostname(hostname: string): Promise<string[]> {
  try {
    const results = await lookup(hostname, { all: true, verbatim: true });
    return [...new Set(results.map((r) => r.address))];
  } catch {
    throw new URLValidationError(`Failed to resolve hostname: ${hostname}`);
  }
}

export interface ValidateUrlOptions {
  readonly allowLocalUrls?: boolean;
}

/**
 * Validate a URL is SSRF-safe. Returns the validated URL on success; throws
 * URLValidationError when the URL is disallowed. Performs DNS resolution for
 * hostname targets so a DNS-rebinding attack that initially resolves to a
 * public address is not reused downstream without a second resolution.
 */
export async function validateUrlSafe(
  url: string,
  options: ValidateUrlOptions = {},
): Promise<string> {
  if (!url || typeof url !== "string") {
    throw new URLValidationError("URL must be a non-empty string");
  }
  const cleaned = url.trim();
  let parsed: URL;
  try {
    parsed = new URL(cleaned);
  } catch {
    throw new URLValidationError("Invalid URL format");
  }
  if (!ALLOWED_SCHEMES.has(parsed.protocol)) {
    throw new URLValidationError(
      `URL scheme '${parsed.protocol.replace(":", "")}' not allowed. Only http/https permitted.`,
    );
  }
  const hostname = parsed.hostname;
  if (!hostname) {
    throw new URLValidationError("URL must have a valid hostname");
  }
  if (BLOCKED_HOSTNAMES.has(hostname.toLowerCase())) {
    throw new URLValidationError("URL hostname is not allowed");
  }

  const allowLocal = isLocalUrlsAllowed(options.allowLocalUrls);

  // Literal IP hostname: validate directly.
  if (isIPv4(hostname) || isIPv6(hostname)) {
    if (!isIpBlocked(hostname)) {
      return cleaned;
    }
    if (allowLocalhostIp(hostname, allowLocal)) {
      return cleaned;
    }
    throw new URLValidationError("URL points to a restricted IP address");
  }

  const resolved = await resolveHostname(hostname);
  if (resolved.length === 0) {
    throw new URLValidationError(`Could not resolve hostname: ${hostname}`);
  }
  for (const ip of resolved) {
    if (!isIpBlocked(ip)) continue;
    if (allowLocalhostIp(ip, allowLocal)) continue;
    throw new URLValidationError("URL resolves to a restricted IP address");
  }
  return cleaned;
}
