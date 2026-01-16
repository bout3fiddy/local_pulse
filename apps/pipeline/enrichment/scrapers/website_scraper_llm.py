"""LLM synthesis helper for website scraping."""

from apps.integrations.openrouter.client import OpenRouterClient
from apps.pipeline.enrichment.config import SCRAPER_TEMPERATURE


async def _synthesize_batch_with_llm(
    scraped_contents: list[str],
    api_key: str,
    model: str,
    max_tokens: int | None = None,
    poster_id: str = None,
    run_id: str = None,
    stage: str = None,
) -> str:
    """
    Synthesize multiple scraped website contents in a SINGLE LLM call.

    @param scraped_contents: List of formatted content blocks
    @type scraped_contents: List[str]
    @param api_key: OpenRouter API key
    @type api_key: str
    @param model: Model identifier
    @type model: str
    @return: Synthesized event context
    @rtype: str
    """
    openrouter = OpenRouterClient(api_key=api_key, model=model)

    combined_content = "\n\n".join(scraped_contents)

    synthesis_prompt = f"""You are consolidating scraped event information into a compact, factual summary.

WEBSITE CONTENTS:
{combined_content}

YOUR TASK:
- De-duplicate and clean the extracted facts
- Keep only concrete, verifiable details (date, time, venue, ticketing, price, participants)
- Do NOT add marketing language or speculation

OUTPUT FORMAT:
- 6-10 short bullet points max
- Each bullet should be a single factual statement
- Include URLs as-is when present

Return ONLY the bullet list, no JSON, no explanations."""

    synthesized = await openrouter.generate_text_async(
        synthesis_prompt,
        max_tokens=max_tokens,
        temperature=SCRAPER_TEMPERATURE,
        poster_id=poster_id,
        run_id=run_id,
        stage=stage,
    )

    return synthesized.strip()
