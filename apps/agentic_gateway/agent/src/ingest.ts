import { join } from 'node:path';

import { loadConfig } from './config.js';
import { runAgenticPipeline } from './agentic_orchestrator.js';
import { parseIngestArgs } from './lib/ingest_args.js';
import { writeJson } from './lib/files.js';
import { buildQualityReport } from './lib/quality.js';

async function main() {
  const { imagePath, adminEmail, userProvidedUrls, locationHint, extraContext, ticketingUrl, venuePlaceId } =
    parseIngestArgs(process.argv.slice(2));
  if (!imagePath) {
    console.error(
      'Usage: bun run ingest -- <image.jpg> [--admin-email you@example.com] [--user-urls <file|csv>] [--location-hint "..."] [--extra-context "..."] [--ticketing-url "..."] [--venue-place-id "..."]'
    );
    process.exit(2);
  }

  const cfg = loadConfig();
  const { state, runDir } = await runAgenticPipeline({
    imagePath,
    adminEmailOverride: adminEmail,
    mode: 'apply',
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

  const status = state.created?.duplicate ? 'duplicate' : state.applyResult ? 'ok' : 'needs_review';

  console.log(
    JSON.stringify(
      {
        status,
        poster_id: state.posterId,
        run_id: state.runId,
        recommendation: report.recommendation,
        validation: state.validation ?? null,
        duplicate: state.created?.duplicate ?? false,
        similarity: state.created?.similarity ?? null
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
