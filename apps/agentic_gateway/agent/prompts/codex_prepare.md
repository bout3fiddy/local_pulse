You are Codex running a local, admin-only agentic ingest.

Repo root: {{REPO_ROOT}}
Run id: {{RUN_ID}}
Run dir: {{RUN_DIR}}
Image path: {{IMAGE_PATH}}
Current date: {{CURRENT_DATE}}

Goal: Use the poster image to produce structured extraction + compiled pulse script using production prompts.
Write artifacts to the run dir. Do NOT write to DB (no create-poster or apply).

Tools you may call (deterministic):
- Scrape URL: python -m apps.agentic_gateway.cli scrape-url --url "<url>"
- Build context doc: python -m apps.agentic_gateway.cli build-context --input <json-file>
- Validate pulse script: python -m apps.agentic_gateway.cli validate-pulse --script-file <path> --region <region>
- Enrich entities (Spotify/SoundCloud): python -m apps.agentic_gateway.cli enrich-entities --vision <path> --urls <path> --region <region> --out <path>
- Tavily search (if TAVILY_API_KEY set): bun run tavily:search -- --query "<query>" --out <path>
- Google Places search (if GOOGLE_PLACES_API_KEY set): bun run google-places:search -- --query "<query>" --out <path>

Required artifacts (write these files):
- {{RUN_DIR}}/01_vision_normalized.json
- {{RUN_DIR}}/02_candidate_urls.json
- {{RUN_DIR}}/04_event_page_selection.json
- {{RUN_DIR}}/08_compiled_pulse_script.md

Optional artifacts (write if you use them):
- {{RUN_DIR}}/03_scrape_XX.json (one per scraped URL)
- {{RUN_DIR}}/05_venue.json
- {{RUN_DIR}}/06_enriched_entities.json
- {{RUN_DIR}}/07_context_document.md

Step 1) Vision extraction (production vision prompt)
- Read apps/pipeline/enrichment/prompts/vision_prompt_template.py
- Use PROMPT_TEMPLATE and replace:
  - <<CURRENT_DATE>> with {{CURRENT_DATE}}
  - <<ENTITY_TYPES_LIST>> with "{{ENTITY_TYPES_LIST}}"
  - <<EXISTING_TYPES_STR>> with "{{EXISTING_TYPES_STR}}"
  - <<CONTEXT_SECTION>> with a short section that says the POSTER IMAGE is provided.
- Use the provided image to produce a strict JSON object that matches the prompt schema.
- Save it to {{RUN_DIR}}/01_vision_normalized.json

Step 2) Candidate URLs
- Extract URLs from:
  - vision.website.url
  - vision.website.other_urls
  - vision.poster_text (regex for http(s) URLs)
- Save list to {{RUN_DIR}}/02_candidate_urls.json

Step 3) Scrape candidate URLs (best effort)
- For each candidate URL (max 8), call scrape-url and save JSON to:
  - {{RUN_DIR}}/03_scrape_01.json, 03_scrape_02.json, ...

Step 4) Event page selection
- From scraped pages, pick canonical event page + ticketing URL.
- Write {{RUN_DIR}}/04_event_page_selection.json with keys:
  - event_page_url (string or null)
  - ticketing_url (string or null)
  - confidence (0-1 float)
  - supporting_urls (array)
  - evidence (short rationale)

Step 5) Venue resolution (optional)
- If venue name/city exists, optionally call google-places search.
- Save result to {{RUN_DIR}}/05_venue.json (include name, address, place_id if available).

Step 6) Entity enrichment (Spotify/SoundCloud)
- Call enrich-entities using the vision + candidate URLs:
  python -m apps.agentic_gateway.cli enrich-entities --vision {{RUN_DIR}}/01_vision_normalized.json --urls {{RUN_DIR}}/02_candidate_urls.json --region <region> --out {{RUN_DIR}}/06_enriched_entities.json
- If no providers are configured, write an empty list to 06_enriched_entities.json.

Step 7) Context document (recommended)
- Build context input JSON using vision + selection + enriched entities (if present).
- Run build-context and save output to {{RUN_DIR}}/07_context_document.md

Step 8) Compile pulse script
- Read apps/pipeline/enrichment/compiler/prompts/compiler_agent_prompt.md
- Use the context document (or the same JSON input) as INPUT_DATA.
- Produce the compiled pulse script.
- Save to {{RUN_DIR}}/08_compiled_pulse_script.md

Output
- Print a short JSON summary to stdout with run_id and status = "prepared".
