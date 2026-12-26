import { stdout } from "node:process";

import {
  hasOption,
  validateFlags,
  type ResolvedEnv,
  type parseArgv,
} from "../lib/runtime";
import type { SuccessEnvelope } from "../lib/emit";
import { fetchCatalog } from "../lib/wire";
import { currentStyles, formatCatalogCities } from "../lib/render";
import { citiesHelp } from "../help";

export async function runCities(
  parsed: ReturnType<typeof parseArgv>,
  env: ResolvedEnv,
): Promise<void> {
  if (hasOption(parsed, "help")) {
    stdout.write(citiesHelp());
    return;
  }
  validateFlags(parsed, "cities", "cities");

  const jsonOutput = hasOption(parsed, "json");
  const quietOutput = hasOption(parsed, "quiet");

  const catalog = await fetchCatalog(env.api_url);

  if (jsonOutput) {
    const envelope: SuccessEnvelope = {
      status: "success",
      code: "cities_listed",
      ...catalog,
    };
    stdout.write(`${JSON.stringify(envelope)}\n`);
    return;
  }

  if (quietOutput) {
    for (const city of catalog.cities) {
      stdout.write(`${city.slug}\n`);
    }
    return;
  }

  stdout.write(formatCatalogCities(catalog, currentStyles()));
}
