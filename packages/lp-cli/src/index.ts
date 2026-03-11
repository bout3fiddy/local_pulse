import { createInterface } from "node:readline/promises";
import { stdin, stdout } from "node:process";

import { Cli, z } from "incur";

import { requireToken } from "./lib/auth";
import { runBatchIngest } from "./lib/batch";
import {
  getCredentialsPath,
  getDefaultApiUrl,
  resolveApiUrl,
  saveCredentials,
} from "./lib/credentials";
import { callMcpTool } from "./lib/mcp-client";
import { isLikelyMcpToken } from "./lib/token";
import { CliApiError, fetchRunStatus, uploadPoster } from "./lib/upload-client";

const cli = Cli.create("lp", {
  version: "0.0.0",
  description: "Local Pulse CLI",
})
  .command("login", {
    description: "Store a Local Pulse CLI token for future CLI commands.",
    options: z.object({
      token: z.string().optional().describe("Local Pulse CLI token"),
      apiUrl: z.string().optional().describe("Override API base URL"),
    }),
    async run(c) {
      const apiUrl = c.options.apiUrl?.trim() || getDefaultApiUrl();
      const token = await resolveLoginToken(c.options.token);
      if (!isLikelyMcpToken(token)) {
        throw new Error("Invalid token format. Expected lp_mcp_<uuid>_<secret>.");
      }

      const capabilities = await callMcpTool<Record<string, unknown>>(apiUrl, "lp.capabilities.get", {});
      await validateLoginToken(apiUrl, token);
      const credentialsPath = await saveCredentials({
        api_url: apiUrl,
        token,
      });

      return {
        saved: true,
        validation: "authenticated_cli_probe",
        api_url: apiUrl,
        credentials_path: credentialsPath,
        capabilities_version: capabilities.version ?? null,
        next: [
          "lp directives",
          'lp search "amsterdam events"',
          "lp ingest ./poster.jpg",
        ],
      };
    },
  })
  .command("directives", {
    description: "Fetch ingest directives and quality gates.",
    async run() {
      const apiUrl = await resolveApiUrl();
      const directives = await callMcpTool<Record<string, unknown>>(
        apiUrl,
        "lp.ingest.get_directives",
        {},
      );
      return directives;
    },
  })
  .command("search", {
    description: "Search existing Local Pulse events.",
    args: z.object({
      query: z.string().describe("Free-text search query"),
    }),
    options: z.object({
      city: z.string().optional().describe("City filter"),
      time: z.enum(["today", "weekend"]).optional().describe("Time intent"),
      tz: z.string().optional().describe("IANA timezone"),
      limit: z.coerce.number().default(10).describe("Result limit"),
      cursor: z.coerce.number().default(0).describe("Pagination cursor"),
    }),
    async run(c) {
      const apiUrl = await resolveApiUrl();
      return await callMcpTool<Record<string, unknown>>(apiUrl, "lp.search.events", {
        query: c.args.query,
        city: c.options.city,
        time_intent: c.options.time,
        timezone: c.options.tz,
        limit: c.options.limit,
        cursor: c.options.cursor,
      });
    },
  })
  .command("event", {
    description: "Fetch event details or a compact summary.",
    args: z.object({
      posterId: z.string().describe("Poster identifier"),
    }),
    options: z.object({
      summary: z.boolean().optional().describe("Use summary response"),
      sections: z
        .string()
        .optional()
        .describe("Comma-separated sections: event,poster,performers,venue,media,pulse_script,links"),
    }),
    async run(c) {
      const apiUrl = await resolveApiUrl();
      const toolName = c.options.summary ? "lp.events.get_summary" : "lp.events.get_detail";
      return await callMcpTool<Record<string, unknown>>(apiUrl, toolName, {
        poster_id: c.args.posterId,
        ...(c.options.summary
          ? {}
          : {
              sections: c.options.sections
                ?.split(",")
                .map((value) => value.trim())
                .filter(Boolean),
            }),
      });
    },
  })
  .command("ingest", {
    description: "Upload a poster directly to the ingestion API.",
    args: z.object({
      file: z.string().optional().describe("Primary media file"),
    }),
    options: z.object({
      url: z.array(z.string()).optional().describe("Repeatable source URL"),
      city: z.string().optional().describe("Location hint"),
      venuePlaceId: z.string().optional().describe("Google Places place ID"),
      context: z.string().optional().describe("Extra enrichment context"),
      ticketUrl: z.string().optional().describe("Ticketing URL"),
      title: z.string().optional().describe("Known event title"),
      datetime: z.string().optional().describe("Known event datetime ISO-8601"),
      venue: z.string().optional().describe("Known venue name"),
      venueCity: z.string().optional().describe("Known venue city"),
      extraMedia: z.array(z.string()).optional().describe("Additional media file"),
      draftId: z.string().optional().describe("Existing draft id"),
      primaryMediaType: z.enum(["image", "video"]).optional().describe("Primary media type"),
      primarySortOrder: z.coerce.number().optional().describe("Primary sort order"),
      batch: z.string().optional().describe("JSONL manifest path"),
      concurrency: z.coerce.number().default(3).describe("Batch concurrency"),
      dryRun: z.boolean().optional().describe("Validate inputs without uploading"),
    }),
    async run(c) {
      const apiUrl = await resolveApiUrl();
      const token = c.options.dryRun ? "" : await requireToken();

      if (c.options.batch) {
        return await runBatchIngest({
          apiUrl,
          token,
          manifestPath: c.options.batch,
          concurrency: c.options.concurrency,
          dryRun: c.options.dryRun,
        });
      }

      if (!c.args.file) {
        throw new Error("Provide a media file or use `--batch <manifest.jsonl>`.");
      }

      const result = await uploadPoster(apiUrl, token, {
        file: c.args.file,
        urls: c.options.url,
        city: c.options.city,
        venuePlaceId: c.options.venuePlaceId,
        context: c.options.context,
        ticketUrl: c.options.ticketUrl,
        title: c.options.title,
        datetime: c.options.datetime,
        venue: c.options.venue,
        venueCity: c.options.venueCity,
        extraMedia: c.options.extraMedia,
        draftId: c.options.draftId,
        primaryMediaType: c.options.primaryMediaType,
        primarySortOrder: c.options.primarySortOrder,
        dryRun: c.options.dryRun,
      });

      return {
        ...result,
        next:
          c.options.dryRun
            ? []
            : [
                ...(typeof result.run_id === "string" ? [`lp status ${result.run_id}`] : []),
                ...(typeof result.poster_id === "string" ? [`lp event ${result.poster_id}`] : []),
              ],
      };
    },
  })
  .command("status", {
    description: "Fetch ingest run status.",
    args: z.object({
      runId: z.string().describe("Ingest run identifier"),
    }),
    options: z.object({
      watch: z.boolean().optional().describe("Poll until terminal"),
      pollInterval: z.coerce.number().default(5).describe("Polling interval in seconds"),
    }),
    async run(c) {
      const apiUrl = await resolveApiUrl();
      const token = await requireToken();
      const observations: Array<Record<string, unknown>> = [];

      while (true) {
        const result = await fetchRunStatus(apiUrl, token, c.args.runId);
        observations.push(result);

        if (!c.options.watch || result.terminal === true) {
          return c.options.watch ? { ...result, observations } : result;
        }

        await sleep(c.options.pollInterval * 1000);
      }
    },
  });

cli.serve();

async function resolveLoginToken(explicitToken?: string): Promise<string> {
  if (explicitToken?.trim()) {
    return explicitToken.trim();
  }

  if (!stdin.isTTY || !stdout.isTTY) {
    throw new Error(
      `No token provided. Visit https://localpulse.nl/mcp-api and rerun with --token, or set LP_TOKEN. Credentials path: ${getCredentialsPath()}`,
    );
  }

  stdout.write("Create or copy a token from https://localpulse.nl/mcp-api\n");
  const readline = createInterface({ input: stdin, output: stdout });
  try {
    const token = await readline.question("Paste token: ");
    if (!token.trim()) {
      throw new Error("Token is required.");
    }
    return token.trim();
  } finally {
    readline.close();
  }
}

function sleep(milliseconds: number): Promise<void> {
  return new Promise((resolve) => {
    setTimeout(resolve, milliseconds);
  });
}

async function validateLoginToken(apiUrl: string, token: string): Promise<void> {
  try {
    await fetchRunStatus(apiUrl, token, "00000000-0000-0000-0000-000000000000");
  } catch (error) {
    if (
      error instanceof CliApiError &&
      error.httpStatus === 404 &&
      error.message === "Ingest run not found"
    ) {
      return;
    }
    throw error;
  }
}
