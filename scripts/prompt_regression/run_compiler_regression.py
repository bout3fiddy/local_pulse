"""
Prompt regression harness for the Pulse compiler.

Runs a curated set of context documents through the compiler prompt
and validates basic output constraints (headliner embed, section headers).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from local_pulse.integrations.openrouter.client import OpenRouterClient
from local_pulse.pipeline.enrichment.compiler.pulse_compiler import OutputCleaner, PromptLoader
from local_pulse.shared.settings import settings

logger = logging.getLogger(__name__)

DEFAULT_OUTPUT_DIR = Path("outputs/prompt_regression")
DEFAULT_CASES_FILE = Path("scripts/prompt_regression/fixtures/index.json")

SPOTIFY_URL_PATTERN = r"https?://open\.spotify\.com/(?:embed/)?(?:artist|track|album|playlist)/[a-zA-Z0-9]+"


@dataclass(frozen=True)
class RegressionCase:
    case_id: str
    context_path: Path
    expect_section: str | None = None
    headliner: str | None = None
    expect_spotify: bool = False


def _load_cases(cases_file: Path) -> list[RegressionCase]:
    data = json.loads(cases_file.read_text(encoding="utf-8"))
    cases: list[RegressionCase] = []
    for item in data:
        cases.append(
            RegressionCase(
                case_id=item["id"],
                context_path=Path(item["context_path"]),
                expect_section=item.get("expect_section"),
                headliner=item.get("headliner"),
                expect_spotify=bool(item.get("expect_spotify", False)),
            )
        )
    return cases


def _validate_output(case: RegressionCase, output: str) -> list[str]:
    warnings: list[str] = []

    if case.expect_section and f"## {case.expect_section}" not in output:
        warnings.append(f"Missing expected section: {case.expect_section}")

    if case.expect_spotify:
        import re

        main_content = output.split("## Entity:", 1)[0]
        spotify_matches = re.findall(SPOTIFY_URL_PATTERN, main_content)
        if len(spotify_matches) != 1:
            warnings.append(
                f"Expected exactly 1 Spotify URL in main content, found {len(spotify_matches)}"
            )
    else:
        if "open.spotify.com" in output:
            warnings.append("Unexpected Spotify URL present in output")

    return warnings


async def _run_case(
    case: RegressionCase,
    *,
    prompt: str,
    client: OpenRouterClient,
    output_dir: Path,
) -> dict[str, Any]:
    context_doc = case.context_path.read_text(encoding="utf-8")
    full_prompt = f"{prompt}\n\n---\n\n## CONTEXT DOCUMENT\n\n{context_doc}"

    response = await client.generate_text_async(
        query=full_prompt,
        max_tokens=settings.compiler_max_tokens,
        temperature=0.3,
        stage="prompt_regression",
    )

    cleaner = OutputCleaner()
    cleaned = cleaner.clean(response)

    warnings = _validate_output(case, cleaned)

    output_path = output_dir / f"{case.case_id}.md"
    output_path.write_text(cleaned, encoding="utf-8")

    return {
        "case_id": case.case_id,
        "output_path": str(output_path),
        "warnings": warnings,
    }


async def _run_all(
    cases: list[RegressionCase],
    *,
    model: str,
    output_dir: Path,
) -> list[dict[str, Any]]:
    output_dir.mkdir(parents=True, exist_ok=True)
    prompt = PromptLoader().load()
    client = OpenRouterClient(api_key=settings.openrouter_api_key, model=model)

    results: list[dict[str, Any]] = []
    for case in cases:
        result = await _run_case(
            case,
            prompt=prompt,
            client=client,
            output_dir=output_dir,
        )
        results.append(result)
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="Run compiler prompt regression cases.")
    parser.add_argument(
        "--cases-file",
        type=Path,
        default=DEFAULT_CASES_FILE,
        help="Path to JSON file describing regression cases.",
    )
    parser.add_argument(
        "--model",
        type=str,
        default=settings.text_model or "",
        help="OpenRouter model to use for compilation.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help="Directory to write compiler outputs.",
    )

    args = parser.parse_args()

    if not settings.openrouter_api_key:
        raise RuntimeError("OPENROUTER_API_KEY is required to run prompt regression.")
    if not args.model:
        raise RuntimeError("TEXT_MODEL or --model must be set to run prompt regression.")

    cases = _load_cases(args.cases_file)
    results = asyncio.run(_run_all(cases, model=args.model, output_dir=args.output_dir))

    summary_path = args.output_dir / "summary.json"
    summary_path.write_text(json.dumps(results, indent=2), encoding="utf-8")

    warning_count = sum(len(result["warnings"]) for result in results)
    logger.info("Prompt regression complete. %s warnings.", warning_count)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main()
