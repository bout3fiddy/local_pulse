import asyncio
import pytest

from de_onderbuik_v4.core.extraction.unified import UnifiedExtractor


@pytest.mark.asyncio
async def test_unified_emits_search_strings(monkeypatch):
    extractor = UnifiedExtractor()

    async def fake_extract_with_schema(content, schema, examples=None):
        return {
            'event_name': 'Late Night Jazz',
            'venue_name': 'Paradiso',
            'date': '2025-03-22',
            'time': '21:30',
            'artists': ['Artvark Saxophone Quartet'],
            'description': 'A great night of jazz.'
        }

    monkeypatch.setattr(extractor, "_extract_with_schema", fake_extract_with_schema)

    res = await extractor.extract_event("dummy")
    assert isinstance(res.search_strings, dict)
    assert res.search_strings.get('event', {}).get('primary')
    assert res.search_strings.get('venue', {}).get('primary')
    assert res.search_strings.get('entity', {}).get('primary')


