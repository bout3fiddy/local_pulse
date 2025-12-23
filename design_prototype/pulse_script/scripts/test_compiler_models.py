#!/usr/bin/env python3
"""
Pulse Script Compiler - Multi-Model Comparison Test

Purpose:
    Tests the Pulse Script compiler prompt against multiple LLM models
    to compare output quality, token usage, and costs.

Usage:
    python design_prototype/pulse_script/scripts/test_compiler_models.py
"""

import asyncio
import json
import os
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

import asyncpg
import requests
from dotenv import load_dotenv

load_dotenv()

# Models to test
MODELS = [
    {
        "id": "google/gemini-3-flash-preview",
        "name": "Gemini 3.0 Flash",
        "input_cost": 0.50,
        "output_cost": 3.00,
    },
]

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1/chat/completions"


@dataclass
class ModelResult:
    model_id: str
    model_name: str
    output: str
    input_tokens: int
    output_tokens: int
    input_cost: float
    output_cost: float
    total_cost: float
    latency_seconds: float
    error: Optional[str] = None


def load_prompt() -> str:
    """Load the compiler prompt from the prompts folder."""
    prompt_path = Path(__file__).parent.parent / "prompts" / "compiler_agent_prompt.md"
    with open(prompt_path) as f:
        return f.read()


async def get_context_document(poster_id: str) -> Optional[str]:
    """Fetch context document from local database."""
    db_url = os.getenv("DATABASE_URL_LOCAL") or os.getenv("DATABASE_URL")
    conn = await asyncpg.connect(db_url)
    try:
        row = await conn.fetchrow(
            """
            SELECT context_document
            FROM vision_analysis
            WHERE poster_id = $1
        """,
            poster_id,
        )
        return row["context_document"] if row else None
    finally:
        await conn.close()


def call_openrouter(model_id: str, system_prompt: str, user_message: str) -> dict:
    """Make API call to OpenRouter."""
    api_key = os.getenv("OPENROUTER_API_KEY")
    if not api_key:
        raise ValueError("OPENROUTER_API_KEY not set")

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://github.com/local-pulse/local-pulse",
        "X-Title": "Pulse Script Compiler Test",
    }

    payload = {
        "model": model_id,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ],
        "max_tokens": 4096,
        "temperature": 0.3,
    }

    start_time = time.time()
    response = requests.post(OPENROUTER_BASE_URL, headers=headers, json=payload, timeout=120)
    latency = time.time() - start_time

    if response.status_code != 200:
        return {"error": f"Status {response.status_code}: {response.text}", "latency": latency}

    data = response.json()
    return {"data": data, "latency": latency}


def test_model(model_config: dict, system_prompt: str, context_doc: str) -> ModelResult:
    """Test a single model and return results."""
    print(f"\n{'='*60}")
    print(f"Testing: {model_config['name']} ({model_config['id']})")
    print(f"{'='*60}")

    user_message = f"""Compile the following Context Document into a Pulse Script:

{context_doc}"""

    result = call_openrouter(model_config["id"], system_prompt, user_message)

    if "error" in result:
        return ModelResult(
            model_id=model_config["id"],
            model_name=model_config["name"],
            output="",
            input_tokens=0,
            output_tokens=0,
            input_cost=0,
            output_cost=0,
            total_cost=0,
            latency_seconds=result["latency"],
            error=result["error"],
        )

    data = result["data"]
    usage = data.get("usage", {})
    input_tokens = usage.get("prompt_tokens", 0)
    output_tokens = usage.get("completion_tokens", 0)

    # Calculate costs
    input_cost = (input_tokens / 1_000_000) * model_config["input_cost"]
    output_cost = (output_tokens / 1_000_000) * model_config["output_cost"]
    total_cost = input_cost + output_cost

    output_text = data["choices"][0]["message"]["content"] if data.get("choices") else ""

    return ModelResult(
        model_id=model_config["id"],
        model_name=model_config["name"],
        output=output_text,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        input_cost=input_cost,
        output_cost=output_cost,
        total_cost=total_cost,
        latency_seconds=result["latency"],
    )


def print_result(result: ModelResult):
    """Print formatted result for a model."""
    if result.error:
        print(f"\n❌ ERROR: {result.error}")
        return

    print("\n📊 Stats:")
    print(f"   Input tokens:  {result.input_tokens:,}")
    print(f"   Output tokens: {result.output_tokens:,}")
    print(f"   Input cost:    ${result.input_cost:.6f}")
    print(f"   Output cost:   ${result.output_cost:.6f}")
    print(f"   Total cost:    ${result.total_cost:.6f}")
    print(f"   Latency:       {result.latency_seconds:.2f}s")
    print(f"\n📝 Output ({len(result.output)} chars):")
    print("-" * 40)
    print(result.output[:2000])
    if len(result.output) > 2000:
        print(f"\n... [truncated, {len(result.output) - 2000} more chars]")


def print_comparison_table(results: list[ModelResult]):
    """Print a comparison table of all results."""
    print(f"\n{'='*80}")
    print("COMPARISON SUMMARY")
    print(f"{'='*80}")

    # Header
    print(
        f"\n{'Model':<30} {'In Tok':>10} {'Out Tok':>10} {'Cost':>12} {'Latency':>10} {'Status':>10}"
    )
    print("-" * 82)

    for r in results:
        status = "✅ OK" if not r.error else "❌ FAIL"
        print(
            f"{r.model_name:<30} {r.input_tokens:>10,} {r.output_tokens:>10,} ${r.total_cost:>10.6f} {r.latency_seconds:>9.2f}s {status:>10}"
        )

    # Totals
    total_cost = sum(r.total_cost for r in results if not r.error)
    print("-" * 82)
    print(f"{'TOTAL':<30} {'':<10} {'':<10} ${total_cost:>10.6f}")


async def main():
    print("=" * 60)
    print("PULSE SCRIPT COMPILER - MULTI-MODEL COMPARISON")
    print("=" * 60)

    # Load prompt
    print("\n📄 Loading compiler prompt...")
    system_prompt = load_prompt()
    print(f"   Prompt length: {len(system_prompt)} chars")

    # Get context document from command line argument or fetch from database
    if len(sys.argv) > 1:
        # Context document provided as argument (from select_poster.py via refresh.sh)
        arg = sys.argv[1]
        
        # Check if argument is a file path
        if os.path.isfile(arg):
            # File path provided - read from file
            with open(arg, "r", encoding="utf-8") as f:
                context_doc = f.read()
            print(f"\n📥 Using context document from file: {arg}")
        else:
            # Treat as context document string (for backward compatibility)
            context_doc = arg
            print(f"\n📥 Using context document from argument")
        
        print(f"   Context length: {len(context_doc)} chars")
    else:
        # Fallback: Fetch context document from database (legacy behavior)
        poster_id = "986317ad-d935-45ba-b94d-a7deb04c1137"  # Omar Souleyman
        print(f"\n📥 Fetching context document for poster: {poster_id}")
        context_doc = await get_context_document(poster_id)

        if not context_doc:
            print("❌ Failed to fetch context document")
            return

        print(f"   Context length: {len(context_doc)} chars")
        print("\n" + "-" * 40)
        print("CONTEXT DOCUMENT:")
        print("-" * 40)
        print(context_doc)

    # Test each model
    results = []
    for model_config in MODELS:
        try:
            result = test_model(model_config, system_prompt, context_doc)
            results.append(result)
            print_result(result)
        except Exception as e:
            print(f"\n❌ Exception testing {model_config['name']}: {e}")
            results.append(
                ModelResult(
                    model_id=model_config["id"],
                    model_name=model_config["name"],
                    output="",
                    input_tokens=0,
                    output_tokens=0,
                    input_cost=0,
                    output_cost=0,
                    total_cost=0,
                    latency_seconds=0,
                    error=str(e),
                )
            )

    # Print comparison
    print_comparison_table(results)

    # Save full outputs to file
    output_path = Path(__file__).parent / "compiler_test_results.json"
    with open(output_path, "w") as f:
        json.dump(
            [
                {
                    "model_id": r.model_id,
                    "model_name": r.model_name,
                    "input_tokens": r.input_tokens,
                    "output_tokens": r.output_tokens,
                    "total_cost": r.total_cost,
                    "latency_seconds": r.latency_seconds,
                    "output": r.output,
                    "error": r.error,
                }
                for r in results
            ],
            f,
            indent=2,
        )

    print(f"\n💾 Full results saved to: {output_path}")

    # Update sample-data.js with the first successful result
    successful_results = [r for r in results if not r.error and r.output]
    if successful_results:
        markdown_output = successful_results[0].output
        # Escape backticks and backslashes for JS template literal
        escaped_output = markdown_output.replace("\\", "\\\\").replace("`", "\\`").replace("${", "\\${")
        
        sample_data_path = Path(__file__).parent.parent / "renderer" / "sample-data.js"
        sample_data_content = f'''/**
 * Sample Pulse Script Data
 * 
 * Auto-generated by test_compiler_models.py
 * Model: {successful_results[0].model_name}
 * Generated: {time.strftime("%Y-%m-%d %H:%M:%S")}
 */

const SAMPLE_PULSE_SCRIPT = `{escaped_output}`;

// Export for use
if (typeof module !== 'undefined' && module.exports) {{
    module.exports = SAMPLE_PULSE_SCRIPT;
}}
'''
        with open(sample_data_path, "w") as f:
            f.write(sample_data_content)
        
        print(f"📝 Updated sample-data.js with {len(markdown_output)} chars of markdown")


if __name__ == "__main__":
    asyncio.run(main())
