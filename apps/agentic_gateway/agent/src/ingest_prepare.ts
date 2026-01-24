import { join } from 'node:path';

import { loadConfig } from './config.js';
import { runAgenticPipeline } from './agentic_orchestrator.js';
import { parseIngestArgs } from './lib/ingest_args.js';
import { writeJson } from './lib/files.js';
import { buildQualityReport } from './lib/quality.js';

async function main() {
  const { imagePath, adminEmail, runId, userProvidedUrls, locationHint, extraContext, ticketingUrl, venuePlaceId } =
    parseIngestArgs(process.argv.slice(2), { allowRunId: true });
  if (!imagePath) {
    console.error(
      'Usage: bun run ingest:prepare -- <image.jpg> [--admin-email you@example.com] [--run-id <id>] [--user-urls <file|csv>] [--location-hint "..."] [--extra-context "..."] [--ticketing-url "..."] [--venue-place-id "..."]'
    );
    process.exit(2);
  }

  const cfg = loadConfig();
  const { state, runDir } = await runAgenticPipeline({
    imagePath,
    adminEmailOverride: adminEmail,
    mode: 'prepare',
    runId,
    userProvidedUrls,
    locationHint,
    extraContext,
    ticketingUrl,
    venuePlaceId
  });

  const report = buildQualityReport({
    runId: state.runId,
    imagePath,
    vision: state.vision,
    validation: state.validation,
    region: cfg.defaultRegion,
    compiledScript: state.compiledScript,
    contextDoc: state.updatedContextDoc || state.contextDoc || null,
    enrichedEntities: state.enrichedEntities || null
  });
  await writeJson(join(runDir, 'quality_report.json'), report);

  console.log(
    JSON.stringify(
      {
        status: 'prepared',
        run_id: state.runId,
        recommendation: report.recommendation,
        missing_fields: report.missing_fields,
        warnings: report.warnings
      },
      null,
      2
    )
  );
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
