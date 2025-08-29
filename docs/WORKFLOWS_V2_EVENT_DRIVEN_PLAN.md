# de_onderbuik: Event‑Driven Architecture with Agno Workflows v2 and Hot‑Reload

This document defines the concrete plan to migrate de_onderbuik’s agent workflows to Agno Workflows v2 within an event‑driven (EDA/CQRS) architecture, with YAML‑first control plane and hot‑reload. It references existing code and proposes new files, including drop‑in scaffolds and SEARCH/REPLACE anchors. No functional changes are made by this document; it is a coding plan with examples.

Repository: bout3fiddy/local_pulse  
Branch: refactor/lcel_mcp_googletoolbox  
Scope: ./de_onderbuik (./local_pulse is legacy)

Relevant existing modules (anchors for integration):
- Core
  - de_onderbuik/agent/core/orchestrator.py
  - de_onderbuik/agent/core/workflow_manager.py
  - de_onderbuik/agent/core/plan_executor.py
  - de_onderbuik/agent/core/registry.py
  - de_onderbuik/agent/core/token_counter.py
  - de_onderbuik/agent/core/exceptions.py
  - de_onderbuik/agent/core/protocols.py
- Agents
  - de_onderbuik/agent/agents/static/query_builder.py
  - de_onderbuik/agent/agents/static/data_retrieval.py
  - de_onderbuik/agent/agents/dynamic/enrichment_orchestrator.py
  - de_onderbuik/agent/agents/dynamic/smart_enrichment_orchestrator.py
  - de_onderbuik/agent/agents/dynamic/llm_response_formatter.py
- Enrichment
  - de_onderbuik/agent/enrichment/llm_synthesis_strategy.py
  - de_onderbuik/agent/enrichment/web_enrichment_strategy.py
  - de_onderbuik/agent/enrichment/prompt_templates.py
  - de_onderbuik/agent/enrichment/providers/{base_provider.py,tavily_provider.py,serpapi_provider.py}

Agno Workflows v2 docs: https://docs.agno.com/examples/workflows_2/blog-post-generator

---

## 1) Architectural Goals

- Per‑agent internal logic implemented as Agno Workflows v2 (steps, routers, parallel, caching).
- Inter‑agent orchestration via events (Kafka/Redis Streams).
- YAML‑first control plane (agents, tools, events, memory) with hot‑reload (mtime watchers, staged apply).
- Prompts externalized with versioning; every event carries config_digest and prompt_version.
- Idempotency on consumers; JSON Schema validation on event boundaries.

---

## 2) Event Topics, Schemas, Idempotency

Topics
- query.requested
- retrieval.requested
- retrieval.completed
- enrichment.completed
- response.finalized
- errors.dlq

New files
- de_onderbuik/workflows_v2/schemas/events/query_requested.schema.json
- de_onderbuik/workflows_v2/schemas/events/retrieval_requested.schema.json
- de_onderbuik/workflows_v2/schemas/events/retrieval_completed.schema.json
- de_onderbuik/workflows_v2/schemas/events/enrichment_completed.schema.json
- de_onderbuik/workflows_v2/schemas/events/response_finalized.schema.json

Example schema
```json
{
  "$schema": "http://json-schema.org/draft-07/schema#",
  "title": "QueryRequested",
  "type": "object",
  "required": ["event_id", "occurred_at", "user_query", "locale", "config_digest", "prompt_version"],
  "properties": {
    "event_id": {"type": "string"},
    "occurred_at": {"type": "string", "format": "date-time"},
    "user_query": {"type": "string"},
    "locale": {"type": "string"},
    "config_digest": {"type": "string"},
    "prompt_version": {"type": "string"},
    "meta": {"type": "object"}
  },
  "additionalProperties": false
}
```

Idempotency
- Consumers de‑dupe by event_id (and optional aggregate_version).
- Writes to storages (graph/vector/OLTP) are idempotent by upsert on event_id.
- Retries backoff, dead‑letter to errors.dlq with last error and consumer info.

Validation
- On consume/publish, validate against JSON Schema; reject to DLQ on validation failure.

---

## 3) YAML Control Plane + Hot‑Reload

New files
- de_onderbuik/config/agents.yaml
- de_onderbuik/config/tools.yaml
- de_onderbuik/config/events.yaml
- de_onderbuik/config/memory.yaml
- de_onderbuik/prompts/query_builder/v1.yaml
- de_onderbuik/prompts/enrichment/synthesis_v1.yaml
- de_onderbuik/prompts/formatter/conversational_v1.yaml

Examples

de_onderbuik/config/agents.yaml
```yaml
agents:
  - id: query_builder
    consumes: ["query.requested"]
    emits: ["retrieval.requested"]
    tools: ["intent_detect","date_parser","location_parser","category_parser"]
    instructions_ref: "prompts/query_builder/v1.yaml"
    memory_profile: {name: "minimal", token_budget: 512}

  - id: data_retrieval
    consumes: ["retrieval.requested"]
    emits: ["retrieval.completed"]
    tools: ["tavily_search","serpapi_search"]
    strategy: {name: "parallel_merge", params: {max_concurrency: 2}}
    memory_profile: {name: "none"}
```

de_onderbuik/config/events.yaml
```yaml
topics:
  - id: query.requested
    retention: "7d"
    value_schema: "de_onderbuik/workflows_v2/schemas/events/query_requested.schema.json"
  - id: retrieval.requested
    retention: "7d"
    value_schema: "de_onderbuik/workflows_v2/schemas/events/retrieval_requested.schema.json"
  - id: retrieval.completed
    retention: "7d"
    value_schema: "de_onderbuik/workflows_v2/schemas/events/retrieval_completed.schema.json"
  - id: enrichment.completed
    retention: "7d"
    value_schema: "de_onderbuik/workflows_v2/schemas/events/enrichment_completed.schema.json"
  - id: response.finalized
    retention: "7d"
    value_schema: "de_onderbuik/workflows_v2/schemas/events/response_finalized.schema.json"
  - id: errors.dlq
    retention: "14d"

subscriptions:
  - agent_id: query_builder
    topic: query.requested
    concurrency: 2
    retry: {max_retries: 5, backoff_ms: 2000}
    dlq_topic: errors.dlq
```

Hot‑reload mechanism
- New: de_onderbuik/workflows_v2/adapters/config_loader.py
- Watches mtimes of YAML files and prompts dir; validates against JSON Schemas; on success, computes new digest and rebuilds registries.
- Staged apply for consumers: spin a new instance with new config, drain the old, then flip.

ConfigLoader sketch
```python
# de_onderbuik/workflows_v2/adapters/config_loader.py
import json, yaml, os, hashlib, time
from typing import Dict

class ConfigLoader:
    _current = None
    def __init__(self, base_dir="de_onderbuik/config", prompts_dir="de_onderbuik/prompts"):
        self.base_dir = base_dir
        self.prompts_dir = prompts_dir
        self._snap = {}
        self._load()

    def _digest_file(self, p): 
        with open(p, "rb") as f: 
            return hashlib.sha256(f.read()).hexdigest()

    def _load(self):
        def load_yaml(path): 
            with open(path) as f: 
                return yaml.safe_load(f)
        self.agents = load_yaml(os.path.join(self.base_dir, "agents.yaml"))
        self.tools = load_yaml(os.path.join(self.base_dir, "tools.yaml"))
        self.events = load_yaml(os.path.join(self.base_dir, "events.yaml"))
        self.memory = load_yaml(os.path.join(self.base_dir, "memory.yaml"))
        self._snap = {
            "agents.yaml": self._digest_file(os.path.join(self.base_dir, "agents.yaml")),
            "tools.yaml": self._digest_file(os.path.join(self.base_dir, "tools.yaml")),
            "events.yaml": self._digest_file(os.path.join(self.base_dir, "events.yaml")),
            "memory.yaml": self._digest_file(os.path.join(self.base_dir, "memory.yaml")),
        }

    def digest(self) -> str:
        return hashlib.sha256(json.dumps(self._snap, sort_keys=True).encode()).hexdigest()

    @classmethod
    def current(cls):
        if not cls._current:
            cls._current = ConfigLoader()
        return cls._current
```

PromptManager sketch
```python
# de_onderbuik/workflows_v2/adapters/prompt_manager.py
import os, yaml, hashlib

class PromptManager:
    def __init__(self, prompts_dir="de_onderbuik/prompts"):
        self.dir = prompts_dir
    def get(self, ref: str) -> dict:
        with open(os.path.join(self.dir, ref)) as f:
            return yaml.safe_load(f)
    def version(self, family: str) -> str:
        p = os.path.join(self.dir, family, "v1.yaml")
        with open(p, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()[:8]
```

---

## 4) Tool Registry + IO Contracts

Reuse existing registry patterns and providers; expose tools via import_path in tools.yaml.

New adapter
- de_onderbuik/workflows_v2/adapters/tool_registry_adapter.py

Sketch
```python
# de_onderbuik/workflows_v2/adapters/tool_registry_adapter.py
import importlib
from typing import Any, Dict

class ToolRegistry:
    def __init__(self, tools: Dict[str, Any]):
        self._tools = tools

    @classmethod
    def from_yaml(cls, tools_yaml: Dict) -> "ToolRegistry":
        tools = {}
        for t in tools_yaml.get("tools", []):
            module, attr = t["import_path"].split(":")
            tools[t["id"]] = getattr(importlib.import_module(module), attr)
        return cls(tools)

    def __getattr__(self, name: str):
        return self._tools[name]
```

Example tools.yaml
```yaml
tools:
  - id: "tavily_search"
    import_path: "de_onderbuik.agent.enrichment.providers.tavily_provider:TavilyProvider"
  - id: "serpapi_search"
    import_path: "de_onderbuik.agent.enrichment.providers.serpapi_provider:SerpApiProvider"
  - id: "intent_detect"
    import_path: "de_onderbuik.agent.agents.static.query_builder:detect_intents"
  - id: "date_parser"
    import_path: "de_onderbuik.agent.agents.static.query_builder:parse_dates"
  - id: "location_parser"
    import_path: "de_onderbuik.agent.agents.static.query_builder:parse_location"
  - id: "category_parser"
    import_path: "de_onderbuik.agent.agents.static.query_builder:parse_category"
```

Note: prefer moving helpers from agents into utils if needed to stabilize tool imports.

---

## 5) Agno Workflows v2 per Agent

New directory
- de_onderbuik/workflows_v2/workflows/

Patterns from Agno v2 (as per docs):
- Steps are pure functions that transform state dicts and can call tools/LLMs.
- Routers (conditional branching) for quality gating.
- Parallel execution for independent substeps (e.g., multi‑provider searches).
- Built‑in caching for expensive calls keyed by deterministic inputs.

A) Query Builder

New file: de_onderbuik/workflows_v2/workflows/query_builder_wf.py
```python
from typing import Dict
from de_onderbuik.workflows_v2.adapters.tool_registry_adapter import ToolRegistry
from de_onderbuik/workflows_v2.adapters.prompt_manager import PromptManager

def step_detect_intents(state: Dict, tools: ToolRegistry) -> Dict:
    intents = tools.intent_detect(state["user_query"])
    return {**state, "intents": intents}

def step_parse_slots(state: Dict, tools: ToolRegistry) -> Dict:
    dates = tools.date_parser(state["user_query"])
    location = tools.location_parser(state["user_query"])
    category = tools.category_parser(state["user_query"])
    return {**state, "dates": dates, "location": location, "category": category}

def step_build_structured_query(state: Dict, pm: PromptManager) -> Dict:
    tpl = pm.get("query_builder/v1.yaml")
    # Render prompt with state["intents"], ["dates"], etc. using LLM of choice
    structured_query = {"filters": {"dates": state["dates"], "location": state["location"], "category": state["category"]}}
    return {**state, "structured_query": structured_query}

def workflow(state: Dict, tools: ToolRegistry, pm: PromptManager) -> Dict:
    s1 = step_detect_intents(state, tools)
    s2 = step_parse_slots(s1, tools)
    s3 = step_build_structured_query(s2, pm)
    return s3
```

Reuse knowledge: de_onderbuik/agent/agents/static/query_builder.py functions.

B) Data Retrieval

New file: de_onderbuik/workflows_v2/workflows/data_retrieval_wf.py
```python
from typing import Dict, List
from de_onderbuik.workflows_v2.adapters.tool_registry_adapter import ToolRegistry

def step_parallel_search(state: Dict, tools: ToolRegistry) -> Dict:
    sq = state["structured_query"]
    r1 = tools.tavily_search(sq)
    r2 = tools.serpapi_search(sq)
    artifacts: List[Dict] = r1 + r2
    return {**state, "artifacts": artifacts}

def step_normalize(state: Dict) -> Dict:
    # Normalize schemas, attach provenance
    artifacts = [{"source": a.get("source","tavily"), "title": a.get("title"), "url": a.get("url")} for a in state["artifacts"]]
    return {**state, "artifacts": artifacts}

def workflow(state: Dict, tools: ToolRegistry) -> Dict:
    s1 = step_parallel_search(state, tools)
    s2 = step_normalize(s1)
    return s2
```

Reuse: de_onderbuik/agent/agents/static/data_retrieval.py and providers.

C) Enrichment

New file: de_onderbuik/workflows_v2/workflows/enrichment_wf.py
```python
from typing import Dict, List
from de_onderbuik.workflows_v2.adapters.tool_registry_adapter import ToolRegistry
from de_onderbuik.agent.enrichment.web_enrichment_strategy import WebEnrichmentStrategy
from de_onderbuik.agent.enrichment.llm_synthesis_strategy import LLMSynthesisStrategy

def step_entity_extract(state: Dict, tools: ToolRegistry) -> Dict:
    # Extract candidate entities from artifacts
    entities: List[Dict] = []
    for a in state["artifacts"]:
        # placeholder extraction using tools or regex/helpers
        entities.append({"name": a.get("title"), "source_url": a.get("url")})
    return {**state, "entities": entities}

def step_web_enrich(state: Dict) -> Dict:
    enriched = WebEnrichmentStrategy().run(state["entities"])
    return {**state, "enriched": enriched}

def step_llm_synthesize(state: Dict) -> Dict:
    synthesized = LLMSynthesisStrategy().batch(state["enriched"])
    return {**state, "synthesized": synthesized}

def step_quality_gate(state: Dict) -> Dict:
    # simple router-like gating based on thresholds (placeholder)
    accepted = [e for e in state["synthesized"] if e.get("confidence", 0) >= 0.5]
    return {**state, "enriched_entities": accepted}

def workflow(state: Dict) -> Dict:
    s1 = step_entity_extract(state, None)
    s2 = step_web_enrich(s1)
    s3 = step_llm_synthesize(s2)
    s4 = step_quality_gate(s3)
    return s4
```

Reuse: 
- de_onderbuik/agent/agents/dynamic/enrichment_orchestrator.py
- de_onderbuik/agent/agents/dynamic/smart_enrichment_orchestrator.py
- de_onderbuik/agent/enrichment/{web_enrichment_strategy.py,llm_synthesis_strategy.py}

D) Response Formatter

New file: de_onderbuik/workflows_v2/workflows/response_formatter_wf.py
```python
from typing import Dict
from de_onderbuik.workflows_v2.adapters.prompt_manager import PromptManager
from de_onderbuik.agent.core.token_counter import estimate_tokens  # adjust if needed

def step_render(state: Dict, pm: PromptManager) -> Dict:
    tpl = pm.get("formatter/conversational_v1.yaml")
    # Render using LLM; ensure token budget
    _ = estimate_tokens(str(state["enriched_entities"]))
    final = {"text": "Final formatted response", "data": state["enriched_entities"]}
    return {**state, "final_response": final}

def workflow(state: Dict, pm: PromptManager) -> Dict:
    return step_render(state, pm)
```

Reuse: de_onderbuik/agent/agents/dynamic/llm_response_formatter.py.

---

## 6) Event Consumers and Producers

New directory
- de_onderbuik/workflows_v2/consumers/

Baseline Redis Streams consumer/producer (swap to Kafka by adapter).

redis_consumer.py
```python
import json, os, time
from typing import Callable

class RedisStreamConsumer:
    def __init__(self, topic: str, group: str = "default"):
        self.topic = topic
        self.group = group
    def run(self, handler: Callable[[dict], None]):
        # placeholder loop; integrate actual Redis Streams client
        while False:
            msg = {"value": {}}  # wire up real payload
            handler(msg)

class RedisStreamProducer:
    def publish(self, topic: str, payload: dict):
        # serialize + publish to Redis Streams
        pass
```

Example query builder consumer
```python
# de_onderbuik/workflows_v2/consumers/run_query_builder_consumer.py
import time
from de_onderbuik.workflows_v2.adapters.config_loader import ConfigLoader
from de_onderbuik.workflows_v2.adapters.tool_registry_adapter import ToolRegistry
from de_onderbuik.workflows_v2.adapters.prompt_manager import PromptManager
from de_onderbuik.workflows_v2.workflows.query_builder_wf import workflow as query_builder_wf
from de_onderbuik.workflows_v2.consumers.redis_consumer import RedisStreamConsumer, RedisStreamProducer

def handle_message(msg):
    cfg = ConfigLoader.current()
    tools = ToolRegistry.from_yaml(cfg.tools)
    pm = PromptManager()
    state = msg["value"]
    out = query_builder_wf(state, tools, pm)
    payload = {
        "event_id": state["event_id"],
        "occurred_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "structured_query": out["structured_query"],
        "config_digest": cfg.digest(),
        "prompt_version": pm.version("query_builder")
    }
    RedisStreamProducer().publish("retrieval.requested", payload)

def main():
    RedisStreamConsumer("query.requested", group="query-builder").run(handle_message)
```

Mirror consumers for data_retrieval, enrichment, response_formatter. Add validation and idempotency when wiring real clients.

---

## 7) Memory Profiles and Context Packing

New file
- de_onderbuik/config/memory.yaml
```yaml
profiles:
  - name: minimal
    sources: []
    token_budget: 512
  - name: enrichment_context
    sources: ["vector","graph"]
    token_budget: 1500
    retrieval_k: 8
    compress_strategy: "map-reduce-summarize"
    summarizer_prompt_ref: "prompts/enrichment/synthesis_v1.yaml"
```

Adapter stub
- de_onderbuik/workflows_v2/adapters/memory_adapter.py
```python
class MemoryAdapter:
    def build_context(self, profile: dict, keys: dict) -> dict:
        return {}
```

Each workflow fetches memory context per agent config before LLM steps.

---

## 8) Prompt Externalization and A/B

Prompts live in de_onderbuik/prompts/**. Agents.yaml references prompt family; PromptManager loads specific version. For A/B, add v2.yaml and choose via env or agents.yaml experiment params.

Replace inline prompt usage in:
- de_onderbuik/agent/enrichment/prompt_templates.py
- de_onderbuik/agent/agents/dynamic/llm_response_formatter.py

SEARCH → REPLACE/INSERT anchors
- SEARCH: `PROMPT_` or large triple‑quoted prompt strings
- REPLACE: calls to PromptManager.get("family/vN.yaml") and include prompt_version in logs/events.

---

## 9) Dual‑Mode Migration (In‑Process vs EDA)

- Keep current orchestrator path for now.
- Add feature gate in orchestrator/workflow_manager to publish to bus instead of invoking in‑process.

Anchors

File: de_onderbuik/agent/core/orchestrator.py  
SEARCH:
```
def execute(self, request):
```
INSERT (near start of execute):
```python
if os.getenv("DE_ONDERBUIK_EDA_MODE", "0") == "1":
    # publish request to 'query.requested' and return ack
    # de_onderbuik/workflows_v2/consumers/RedisStreamProducer().publish(...)
    return {"status": "queued"}
```

File: de_onderbuik/agent/core/workflow_manager.py  
SEARCH:
```
def execute_workflow(
```
INSERT:
```python
if os.getenv("DE_ONDERBUIK_EDA_MODE", "0") == "1":
    # route via events.yaml rather than in‑process plan
    # no-op here
    return {"status": "eda"}
```

CLI smoke producer (optional)
- de_onderbuik_cli.py: add a subcommand to publish a query.requested message for EDA smoke runs.

---

## 10) Observability

- Every event payload must include: config_digest, prompt_version, tool_ids used, model, cost snapshot where available.
- For enrichment providers and LLM strategies, include provenance (source URL, hashes).
- Log structured JSON per step with correlation by event_id.

---

## 11) Testing Plan

- JSON Schema validation unit tests for schemas/events/*.schema.json.
- Golden‑path smoke:
  - Publish query.requested → expect response.finalized within timeout; assert schema validity at each hop.
- Property‑based tests for parsers used by tools (dates/locations/categories) using existing test patterns under tests/unit/agent/core and tests/unit/utils.
- Hot‑reload tests:
  - Modify agents.yaml or prompts file; ensure ConfigLoader.digest changes and a new consumer instance is staged without message loss.

---

## 12) File/Dir Additions Summary

Will be created in implementation phases (design finalized here):

- de_onderbuik/workflows_v2/
  - adapters/{config_loader.py,prompt_manager.py,tool_registry_adapter.py,memory_adapter.py}
  - consumers/{redis_consumer.py,kafka_consumer.py,run_query_builder_consumer.py,run_data_retrieval_consumer.py,run_enrichment_consumer.py,run_response_formatter_consumer.py}
  - workflows/{query_builder_wf.py,data_retrieval_wf.py,enrichment_wf.py,response_formatter_wf.py}
  - schemas/events/*.schema.json
- de_onderbuik/config/{agents.yaml,tools.yaml,events.yaml,memory.yaml}
- de_onderbuik/prompts/{query_builder/v1.yaml,enrichment/synthesis_v1.yaml,formatter/conversational_v1.yaml}

No changes to existing modules are required to land this doc; edits will happen in implementation.

---

## 13) E2E Example (Happy Path)

1) CLI publishes:
```json
topic: "query.requested"
{
  "event_id": "uuid-1",
  "occurred_at": "2025-08-29T12:00:00Z",
  "user_query": "What events in Amsterdam this weekend?",
  "locale": "en-NL",
  "config_digest": "abc123",
  "prompt_version": "qv1a2b3c"
}
```

2) query_builder consumer → runs query_builder_wf → publishes retrieval.requested with structured_query.

3) data_retrieval consumer → runs data_retrieval_wf (parallel providers) → publishes retrieval.completed with artifacts + provenance.

4) enrichment consumer → runs enrichment_wf (extract → web_enrich → llm_synthesize → quality_gate) → publishes enrichment.completed.

5) response_formatter consumer → runs response_formatter_wf → publishes response.finalized with final_response and trace.

6) Downstream API or UI consumes response.finalized.

---

## 14) Implementation Notes

- Reuse existing provider classes and strategies; prefer moving small helpers out of agents into tools or utils to keep clear boundaries.
- Ensure TokenCounter guards are applied before LLM calls in workflows.
- Keep initial bus adapter simple (Redis Streams); can switch to Kafka later with kafka_consumer.py implementing the same interface.
- Do not modify tests until the first feature flag rollout; introduce new tests alongside new modules.

---

## 15) Actionable TODOs (developer checklist)

- Create de_onderbuik/workflows_v2/* directories and stub files listed above.
- Add initial YAMLs and prompt files with minimal content.
- Wire ConfigLoader and PromptManager, expose digest and version.
- Implement RedisStreamConsumer/Producer with chosen client; add JSON Schema validation at boundaries.
- Implement four workflow modules using existing code utilities and providers.
- Add CLI “eda:publish” command in de_onderbuik_cli.py to send query.requested.
- Add feature gate in orchestrator/workflow_manager (SEARCH/INSERT as described).
- Add tests: schema validation, smoke E2E, hot‑reload.

This plan is ready for implementation without further structural changes to existing code.
