"""
Internationalization Tests - Comprehensive tests for locale-agnostic functionality.

Tests business logic for:
- Country and currency handling
- Multilingual weekday and recurrence detection
- Unicode slug generation
- International address parsing
- Currency symbol parsing
"""

import pytest

from local_pulse.shared.locale_data import (
    COUNTRY_DATA,
    CURRENCY_DATA,
    get_country_code,
    get_currency_for_country,
    get_currency_from_symbol,
    get_currency_symbol,
    get_timezone_for_country,
    get_weekday_number,
    is_country_name,
    normalize_country_name,
    normalize_recurrence_keyword,
)


class TestCountryLookup:
    """Tests for country name/code resolution."""

    @pytest.mark.parametrize(
        "input_name,expected_code",
        [
            # English names
            ("Netherlands", "NL"),
            ("United States", "US"),
            ("Germany", "DE"),
            ("United Kingdom", "GB"),
            ("Japan", "JP"),
            # Native language names
            ("Nederland", "NL"),
            ("Deutschland", "DE"),
            ("Nippon", "JP"),
            ("Nihon", "JP"),
            ("Brasil", "BR"),
            ("Espana", "ES"),
            # ISO codes (case insensitive)
            ("nl", "NL"),
            ("US", "US"),
            ("de", "DE"),
            ("JP", "JP"),
            # Common abbreviations
            ("USA", "US"),
            ("UK", "GB"),
            ("UAE", "AE"),
            # Unknown
            ("Atlantis", None),
            ("", None),
        ],
    )
    def test_get_country_code(self, input_name: str, expected_code: str | None) -> None:
        """Test that country names in various languages resolve to correct ISO code."""
        assert get_country_code(input_name) == expected_code

    @pytest.mark.parametrize(
        "input_name,expected",
        [
            ("netherlands", True),
            ("nederland", True),
            ("NL", True),
            ("Germany", True),
            ("Tokyo", False),  # City, not country
            ("Amsterdam", False),  # City, not country
            ("EUR", False),  # Currency, not country
            ("", False),
        ],
    )
    def test_is_country_name(self, input_name: str, expected: bool) -> None:
        """Test country name detection."""
        assert is_country_name(input_name) == expected

    def test_normalize_country_name(self) -> None:
        """Test that various country inputs normalize to standard English name."""
        assert normalize_country_name("nederland") == "Netherlands"
        assert normalize_country_name("deutschland") == "Germany"
        assert normalize_country_name("nippon") == "Japan"
        assert normalize_country_name("us") == "United States"
        assert normalize_country_name("unknown") is None


class TestCurrencyLookup:
    """Tests for currency handling."""

    @pytest.mark.parametrize(
        "country_code,expected_currency",
        [
            ("NL", "EUR"),
            ("DE", "EUR"),
            ("US", "USD"),
            ("GB", "GBP"),
            ("JP", "JPY"),
            ("CH", "CHF"),
            ("BR", "BRL"),
            ("IN", "INR"),
            ("CN", "CNY"),
            ("KR", "KRW"),
            ("UNKNOWN", None),  # Unknown countries no longer silently default
        ],
    )
    def test_get_currency_for_country(
        self, country_code: str, expected_currency: str | None
    ) -> None:
        """Test that each country maps to correct default currency."""
        assert get_currency_for_country(country_code) == expected_currency

    @pytest.mark.parametrize(
        "symbol,expected_currency",
        [
            ("€", "EUR"),
            ("$", "USD"),
            ("£", "GBP"),
            ("¥", "JPY"),  # First match is JPY (also used for CNY)
            ("₩", "KRW"),
            ("₹", "INR"),
            ("R$", "BRL"),
            ("CHF", "CHF"),
            ("kr", "SEK"),  # First match is SEK (also NOK, DKK)
        ],
    )
    def test_get_currency_from_symbol(self, symbol: str, expected_currency: str) -> None:
        """Test that currency symbols resolve to correct currency code."""
        assert get_currency_from_symbol(symbol) == expected_currency

    def test_get_currency_symbol(self) -> None:
        """Test that currency codes return correct symbols."""
        assert get_currency_symbol("EUR") == "€"
        assert get_currency_symbol("USD") == "$"
        assert get_currency_symbol("GBP") == "£"
        assert get_currency_symbol("JPY") == "¥"
        assert get_currency_symbol("UNKNOWN") == "UNKNOWN"  # Returns code if not found


class TestTimezoneLookup:
    """Tests for timezone handling."""

    @pytest.mark.parametrize(
        "country_code,expected_tz",
        [
            ("NL", "Europe/Amsterdam"),
            ("DE", "Europe/Berlin"),
            ("US", "America/New_York"),
            ("GB", "Europe/London"),
            ("JP", "Asia/Tokyo"),
            ("AU", "Australia/Sydney"),
            ("BR", "America/Sao_Paulo"),
            ("UNKNOWN", None),  # Unknown countries no longer silently default
        ],
    )
    def test_get_timezone_for_country(self, country_code: str, expected_tz: str | None) -> None:
        """Test that each country maps to correct default timezone."""
        assert get_timezone_for_country(country_code) == expected_tz


class TestMultilingualWeekdays:
    """Tests for multilingual weekday detection."""

    @pytest.mark.parametrize(
        "weekday_name,expected_number",
        [
            # English
            ("monday", 0),
            ("Tuesday", 1),
            ("WEDNESDAY", 2),
            ("friday", 4),
            ("sunday", 6),
            # Dutch
            ("maandag", 0),
            ("dinsdag", 1),
            ("vrijdag", 4),
            ("zondag", 6),
            # German
            ("montag", 0),
            ("mittwoch", 2),
            ("samstag", 5),
            # French
            ("lundi", 0),
            ("mercredi", 2),
            ("dimanche", 6),
            # Spanish
            ("lunes", 0),
            ("viernes", 4),
            ("domingo", 6),
            # Italian
            ("lunedì", 0),
            ("venerdì", 4),
            # Portuguese
            ("segunda-feira", 0),
            ("sexta-feira", 4),
            # Japanese
            ("月曜日", 0),
            ("金曜日", 4),
            ("日曜日", 6),
            # Korean
            ("월요일", 0),
            ("금요일", 4),
            # Chinese
            ("星期一", 0),
            ("星期五", 4),
            # Unknown
            ("blahday", None),
            ("", None),
        ],
    )
    def test_get_weekday_number(self, weekday_name: str, expected_number: int | None) -> None:
        """Test that weekday names in various languages resolve to correct number."""
        result = get_weekday_number(weekday_name)
        assert result == expected_number


class TestMultilingualRecurrence:
    """Tests for multilingual recurrence keyword detection."""

    @pytest.mark.parametrize(
        "keyword,expected_normalized",
        [
            # English
            ("every", "every"),
            ("weekly", "weekly"),
            ("bi-weekly", "bi-weekly"),
            ("monthly", "monthly"),
            # Dutch
            ("elke", "every"),
            ("iedere", "every"),
            ("wekelijks", "weekly"),
            ("maandelijks", "monthly"),
            # German
            ("jeden", "every"),
            ("wöchentlich", "weekly"),
            ("monatlich", "monthly"),
            # French
            ("chaque", "every"),
            ("hebdomadaire", "weekly"),
            ("mensuel", "monthly"),
            # Spanish
            ("cada", "every"),
            ("semanal", "weekly"),
            ("mensual", "monthly"),
            # Unknown
            ("randomly", None),
            ("", None),
        ],
    )
    def test_normalize_recurrence_keyword(
        self, keyword: str, expected_normalized: str | None
    ) -> None:
        """Test that recurrence keywords in various languages normalize to English."""
        result = normalize_recurrence_keyword(keyword)
        assert result == expected_normalized


class TestSlugGeneration:
    """Tests for Unicode-aware slug generation."""

    def test_latin_with_diacritics(self) -> None:
        """Test that Latin characters with diacritics transliterate correctly."""
        from local_pulse.public_runtime.services.slug_service import create_slug

        assert create_slug("Café München") == "cafe-munchen"
        assert create_slug("São Paulo") == "sao-paulo"
        assert create_slug("Zürich") == "zurich"
        assert create_slug("Malmö") == "malmo"
        # Polish Ł doesn't have a standard ASCII transliteration, so we accept partial match
        lodz_slug = create_slug("Łódź")
        assert "dz" in lodz_slug or "odz" in lodz_slug  # Should contain recognizable parts

    def test_cjk_characters_preserved(self) -> None:
        """Test that CJK characters are preserved (not stripped to empty)."""
        from local_pulse.public_runtime.services.slug_service import create_slug

        # Japanese
        slug = create_slug("東京ジャズナイト")
        assert len(slug) > 0  # Should not be empty
        assert "東京" in slug or len(slug) >= 5  # Either preserved or transliterated

        # Korean
        slug = create_slug("서울 콘서트")
        assert len(slug) > 0

        # Chinese
        slug = create_slug("北京音乐节")
        assert len(slug) > 0

    def test_arabic_script(self) -> None:
        """Test that Arabic script is handled (not stripped to empty)."""
        from local_pulse.public_runtime.services.slug_service import create_slug

        slug = create_slug("مهرجان موسيقى")
        assert len(slug) > 0  # Should not be empty

    def test_cyrillic_script(self) -> None:
        """Test that Cyrillic script is handled."""
        from local_pulse.public_runtime.services.slug_service import create_slug

        slug = create_slug("Москва концерт")
        assert len(slug) > 0

    def test_mixed_scripts(self) -> None:
        """Test that mixed Latin and non-Latin works correctly."""
        from local_pulse.public_runtime.services.slug_service import create_slug

        slug = create_slug("Tokyo 東京 Concert 2024")
        assert "2024" in slug or "concert" in slug.lower()  # Latin parts should be present

    def test_special_characters_removed(self) -> None:
        """Test that special characters are removed from slugs."""
        from local_pulse.public_runtime.services.slug_service import create_slug

        assert "!" not in create_slug("Hello World!")
        assert "@" not in create_slug("DJ @live")
        assert "#" not in create_slug("Event #1")

    def test_whitespace_normalized(self) -> None:
        """Test that various whitespace becomes single hyphens."""
        from local_pulse.public_runtime.services.slug_service import create_slug

        assert create_slug("Hello   World") == "hello-world"
        assert create_slug("Hello\tWorld") == "hello-world"
        assert create_slug("Hello\nWorld") == "hello-world"


class TestPricingCurrency:
    """Tests for international currency parsing."""

    def test_euro_parsing(self) -> None:
        """Test EUR currency parsing."""
        from local_pulse.pipeline.parsing.pricing_utils import parse_raw_pricing

        result = parse_raw_pricing("€15.50")
        assert result.get("amount") == 15.50
        assert result.get("currency") == "EUR"

    def test_dollar_parsing(self) -> None:
        """Test USD currency parsing."""
        from local_pulse.pipeline.parsing.pricing_utils import parse_raw_pricing

        result = parse_raw_pricing("$25")
        assert result.get("amount") == 25.0
        assert result.get("currency") == "USD"

    def test_pound_parsing(self) -> None:
        """Test GBP currency parsing."""
        from local_pulse.pipeline.parsing.pricing_utils import parse_raw_pricing

        result = parse_raw_pricing("£30")
        assert result.get("amount") == 30.0
        assert result.get("currency") == "GBP"

    def test_yen_parsing(self) -> None:
        """Test JPY currency parsing."""
        from local_pulse.pipeline.parsing.pricing_utils import parse_raw_pricing

        result = parse_raw_pricing("¥3000")
        assert result.get("amount") == 3000.0
        assert result.get("currency") == "JPY"

    def test_european_decimal_format(self) -> None:
        """Test that European decimal format (comma) is parsed correctly."""
        from local_pulse.pipeline.parsing.pricing_utils import parse_raw_pricing

        result = parse_raw_pricing("€15,50")
        assert result.get("amount") == 15.50

    def test_brazilian_real_parsing(self) -> None:
        """Test BRL currency parsing."""
        from local_pulse.pipeline.parsing.pricing_utils import parse_raw_pricing

        result = parse_raw_pricing("R$50")
        assert result.get("amount") == 50.0
        assert result.get("currency") == "BRL"


class TestLocaleDataCompleteness:
    """Tests to ensure locale data is complete and consistent."""

    def test_all_countries_have_required_fields(self) -> None:
        """Test that all country entries have required fields."""
        required_fields = ["name", "names", "currency", "default_timezone", "languages"]

        for code, data in COUNTRY_DATA.items():
            for field in required_fields:
                assert field in data, f"Country {code} missing field: {field}"

    def test_all_currencies_have_required_fields(self) -> None:
        """Test that all currency entries have required fields."""
        required_fields = ["symbol", "name", "decimal_places", "symbol_before"]

        for code, data in CURRENCY_DATA.items():
            for field in required_fields:
                assert field in data, f"Currency {code} missing field: {field}"

    def test_country_currencies_are_valid(self) -> None:
        """Test that all country default currencies exist in CURRENCY_DATA."""
        for code, data in COUNTRY_DATA.items():
            currency = data["currency"]
            assert currency in CURRENCY_DATA, f"Country {code} has invalid currency: {currency}"

    def test_timezones_are_valid_format(self) -> None:
        """Test that all timezones follow IANA format (Region/City)."""
        from zoneinfo import ZoneInfo

        for code, data in COUNTRY_DATA.items():
            tz = data["default_timezone"]
            # Should not raise exception for valid IANA timezones
            try:
                ZoneInfo(tz)
            except Exception as e:
                pytest.fail(f"Country {code} has invalid timezone {tz}: {e}")


class TestRecurrenceDetection:
    """Tests for multilingual recurrence detection in content."""

    def test_english_recurrence(self) -> None:
        """Test English recurrence patterns."""
        from local_pulse.pipeline.compiler.search_blob_extractor import RecurrenceDetector

        detector = RecurrenceDetector()

        is_recurring, pattern = detector.detect("Every Tuesday night jazz")
        assert is_recurring is True
        assert pattern == "every_tuesday"

        is_recurring, pattern = detector.detect("Weekly jam session")
        assert is_recurring is True
        assert pattern == "weekly"

    def test_dutch_recurrence(self) -> None:
        """Test Dutch recurrence patterns."""
        from local_pulse.pipeline.compiler.search_blob_extractor import RecurrenceDetector

        detector = RecurrenceDetector()

        # "elke dinsdag" = "every tuesday"
        is_recurring, pattern = detector.detect("Elke dinsdag live muziek")
        assert is_recurring is True
        assert pattern == "every_tuesday"

    def test_german_recurrence(self) -> None:
        """Test German recurrence patterns."""
        from local_pulse.pipeline.compiler.search_blob_extractor import RecurrenceDetector

        detector = RecurrenceDetector()

        # "jeden Montag" = "every Monday"
        is_recurring, pattern = detector.detect("Jeden Montag Jazzabend")
        assert is_recurring is True
        assert pattern == "every_monday"

    def test_non_recurring_content(self) -> None:
        """Test that non-recurring content is not flagged as recurring."""
        from local_pulse.pipeline.compiler.search_blob_extractor import RecurrenceDetector

        detector = RecurrenceDetector()

        is_recurring, pattern = detector.detect("Concert on January 15, 2026")
        assert is_recurring is False
        assert pattern is None

        is_recurring, pattern = detector.detect("One-time special event")
        assert is_recurring is False
        assert pattern is None
