"""
Internationalized Locale Data - Country, Currency, Timezone, and Language support.

Purpose:
    Centralized locale data for international event handling.
    Provides mappings and utilities for countries, currencies, timezones, and languages.

Design Philosophy:
    - Data-driven: All locale data is configurable, not hardcoded in business logic
    - Extensible: Easy to add new countries, currencies, and languages
    - Standards-based: Uses ISO codes (ISO 3166-1, ISO 4217, IANA timezones)

Usage:
    from apps.shared.locale_data import (
        get_currency_for_country,
        get_timezone_for_country,
        normalize_country_name,
    )
"""

from typing import Any

# =============================================================================
# Country Data - ISO 3166-1 alpha-2 codes with metadata
# =============================================================================

COUNTRY_DATA: dict[str, dict[str, Any]] = {
    # Europe
    "NL": {
        "name": "Netherlands",
        "names": ["netherlands", "nederland", "nl", "holland", "the netherlands"],
        "currency": "EUR",
        "default_timezone": "Europe/Amsterdam",
        "languages": ["nl", "en"],
    },
    "DE": {
        "name": "Germany",
        "names": ["germany", "deutschland", "de", "bundesrepublik"],
        "currency": "EUR",
        "default_timezone": "Europe/Berlin",
        "languages": ["de"],
    },
    "BE": {
        "name": "Belgium",
        "names": ["belgium", "belgie", "belgique", "be"],
        "currency": "EUR",
        "default_timezone": "Europe/Brussels",
        "languages": ["nl", "fr", "de"],
    },
    "FR": {
        "name": "France",
        "names": ["france", "fr", "republique francaise"],
        "currency": "EUR",
        "default_timezone": "Europe/Paris",
        "languages": ["fr"],
    },
    "ES": {
        "name": "Spain",
        "names": ["spain", "espana", "es", "espagne"],
        "currency": "EUR",
        "default_timezone": "Europe/Madrid",
        "languages": ["es", "ca", "gl", "eu"],
    },
    "IT": {
        "name": "Italy",
        "names": ["italy", "italia", "it"],
        "currency": "EUR",
        "default_timezone": "Europe/Rome",
        "languages": ["it"],
    },
    "PT": {
        "name": "Portugal",
        "names": ["portugal", "pt"],
        "currency": "EUR",
        "default_timezone": "Europe/Lisbon",
        "languages": ["pt"],
    },
    "AT": {
        "name": "Austria",
        "names": ["austria", "osterreich", "at"],
        "currency": "EUR",
        "default_timezone": "Europe/Vienna",
        "languages": ["de"],
    },
    "CH": {
        "name": "Switzerland",
        "names": ["switzerland", "schweiz", "suisse", "svizzera", "ch"],
        "currency": "CHF",
        "default_timezone": "Europe/Zurich",
        "languages": ["de", "fr", "it", "rm"],
    },
    "GB": {
        "name": "United Kingdom",
        "names": ["united kingdom", "uk", "gb", "britain", "england", "scotland", "wales"],
        "currency": "GBP",
        "default_timezone": "Europe/London",
        "languages": ["en"],
    },
    "IE": {
        "name": "Ireland",
        "names": ["ireland", "ie", "eire"],
        "currency": "EUR",
        "default_timezone": "Europe/Dublin",
        "languages": ["en", "ga"],
    },
    "SE": {
        "name": "Sweden",
        "names": ["sweden", "sverige", "se"],
        "currency": "SEK",
        "default_timezone": "Europe/Stockholm",
        "languages": ["sv"],
    },
    "NO": {
        "name": "Norway",
        "names": ["norway", "norge", "no"],
        "currency": "NOK",
        "default_timezone": "Europe/Oslo",
        "languages": ["no", "nb", "nn"],
    },
    "DK": {
        "name": "Denmark",
        "names": ["denmark", "danmark", "dk"],
        "currency": "DKK",
        "default_timezone": "Europe/Copenhagen",
        "languages": ["da"],
    },
    "FI": {
        "name": "Finland",
        "names": ["finland", "suomi", "fi"],
        "currency": "EUR",
        "default_timezone": "Europe/Helsinki",
        "languages": ["fi", "sv"],
    },
    "PL": {
        "name": "Poland",
        "names": ["poland", "polska", "pl"],
        "currency": "PLN",
        "default_timezone": "Europe/Warsaw",
        "languages": ["pl"],
    },
    "CZ": {
        "name": "Czech Republic",
        "names": ["czech republic", "czechia", "cesko", "cz"],
        "currency": "CZK",
        "default_timezone": "Europe/Prague",
        "languages": ["cs"],
    },
    "GR": {
        "name": "Greece",
        "names": ["greece", "hellas", "ellada", "gr"],
        "currency": "EUR",
        "default_timezone": "Europe/Athens",
        "languages": ["el"],
    },
    # Americas
    "US": {
        "name": "United States",
        "names": ["united states", "usa", "us", "america", "united states of america"],
        "currency": "USD",
        "default_timezone": "America/New_York",
        "languages": ["en", "es"],
    },
    "CA": {
        "name": "Canada",
        "names": ["canada", "ca"],
        "currency": "CAD",
        "default_timezone": "America/Toronto",
        "languages": ["en", "fr"],
    },
    "MX": {
        "name": "Mexico",
        "names": ["mexico", "mx", "mejico"],
        "currency": "MXN",
        "default_timezone": "America/Mexico_City",
        "languages": ["es"],
    },
    "BR": {
        "name": "Brazil",
        "names": ["brazil", "brasil", "br"],
        "currency": "BRL",
        "default_timezone": "America/Sao_Paulo",
        "languages": ["pt"],
    },
    "AR": {
        "name": "Argentina",
        "names": ["argentina", "ar"],
        "currency": "ARS",
        "default_timezone": "America/Argentina/Buenos_Aires",
        "languages": ["es"],
    },
    "CO": {
        "name": "Colombia",
        "names": ["colombia", "co"],
        "currency": "COP",
        "default_timezone": "America/Bogota",
        "languages": ["es"],
    },
    "CL": {
        "name": "Chile",
        "names": ["chile", "cl"],
        "currency": "CLP",
        "default_timezone": "America/Santiago",
        "languages": ["es"],
    },
    # Asia-Pacific
    "JP": {
        "name": "Japan",
        "names": ["japan", "nippon", "nihon", "jp"],
        "currency": "JPY",
        "default_timezone": "Asia/Tokyo",
        "languages": ["ja"],
    },
    "KR": {
        "name": "South Korea",
        "names": ["south korea", "korea", "kr", "hanguk"],
        "currency": "KRW",
        "default_timezone": "Asia/Seoul",
        "languages": ["ko"],
    },
    "CN": {
        "name": "China",
        "names": ["china", "cn", "zhongguo", "prc"],
        "currency": "CNY",
        "default_timezone": "Asia/Shanghai",
        "languages": ["zh"],
    },
    "TW": {
        "name": "Taiwan",
        "names": ["taiwan", "tw"],
        "currency": "TWD",
        "default_timezone": "Asia/Taipei",
        "languages": ["zh"],
    },
    "HK": {
        "name": "Hong Kong",
        "names": ["hong kong", "hk"],
        "currency": "HKD",
        "default_timezone": "Asia/Hong_Kong",
        "languages": ["zh", "en"],
    },
    "SG": {
        "name": "Singapore",
        "names": ["singapore", "sg"],
        "currency": "SGD",
        "default_timezone": "Asia/Singapore",
        "languages": ["en", "zh", "ms", "ta"],
    },
    "AU": {
        "name": "Australia",
        "names": ["australia", "au"],
        "currency": "AUD",
        "default_timezone": "Australia/Sydney",
        "languages": ["en"],
    },
    "NZ": {
        "name": "New Zealand",
        "names": ["new zealand", "nz", "aotearoa"],
        "currency": "NZD",
        "default_timezone": "Pacific/Auckland",
        "languages": ["en", "mi"],
    },
    "IN": {
        "name": "India",
        "names": ["india", "in", "bharat"],
        "currency": "INR",
        "default_timezone": "Asia/Kolkata",
        "languages": ["hi", "en"],
    },
    "TH": {
        "name": "Thailand",
        "names": ["thailand", "th", "siam"],
        "currency": "THB",
        "default_timezone": "Asia/Bangkok",
        "languages": ["th"],
    },
    "ID": {
        "name": "Indonesia",
        "names": ["indonesia", "id"],
        "currency": "IDR",
        "default_timezone": "Asia/Jakarta",
        "languages": ["id"],
    },
    "MY": {
        "name": "Malaysia",
        "names": ["malaysia", "my"],
        "currency": "MYR",
        "default_timezone": "Asia/Kuala_Lumpur",
        "languages": ["ms", "en", "zh"],
    },
    "PH": {
        "name": "Philippines",
        "names": ["philippines", "ph", "pilipinas"],
        "currency": "PHP",
        "default_timezone": "Asia/Manila",
        "languages": ["tl", "en"],
    },
    "VN": {
        "name": "Vietnam",
        "names": ["vietnam", "vn", "viet nam"],
        "currency": "VND",
        "default_timezone": "Asia/Ho_Chi_Minh",
        "languages": ["vi"],
    },
    # Middle East & Africa
    "AE": {
        "name": "United Arab Emirates",
        "names": ["united arab emirates", "uae", "ae", "emirates"],
        "currency": "AED",
        "default_timezone": "Asia/Dubai",
        "languages": ["ar", "en"],
    },
    "SA": {
        "name": "Saudi Arabia",
        "names": ["saudi arabia", "sa", "ksa"],
        "currency": "SAR",
        "default_timezone": "Asia/Riyadh",
        "languages": ["ar"],
    },
    "IL": {
        "name": "Israel",
        "names": ["israel", "il"],
        "currency": "ILS",
        "default_timezone": "Asia/Jerusalem",
        "languages": ["he", "ar"],
    },
    "TR": {
        "name": "Turkey",
        "names": ["turkey", "turkiye", "tr"],
        "currency": "TRY",
        "default_timezone": "Europe/Istanbul",
        "languages": ["tr"],
    },
    "ZA": {
        "name": "South Africa",
        "names": ["south africa", "za"],
        "currency": "ZAR",
        "default_timezone": "Africa/Johannesburg",
        "languages": ["en", "af", "zu", "xh"],
    },
    "EG": {
        "name": "Egypt",
        "names": ["egypt", "eg", "misr"],
        "currency": "EGP",
        "default_timezone": "Africa/Cairo",
        "languages": ["ar"],
    },
    "NG": {
        "name": "Nigeria",
        "names": ["nigeria", "ng"],
        "currency": "NGN",
        "default_timezone": "Africa/Lagos",
        "languages": ["en"],
    },
    "KE": {
        "name": "Kenya",
        "names": ["kenya", "ke"],
        "currency": "KES",
        "default_timezone": "Africa/Nairobi",
        "languages": ["en", "sw"],
    },
    "MA": {
        "name": "Morocco",
        "names": ["morocco", "ma", "maroc", "maghrib"],
        "currency": "MAD",
        "default_timezone": "Africa/Casablanca",
        "languages": ["ar", "fr"],
    },
    # Russia & CIS
    "RU": {
        "name": "Russia",
        "names": ["russia", "ru", "rossiya"],
        "currency": "RUB",
        "default_timezone": "Europe/Moscow",
        "languages": ["ru"],
    },
    "UA": {
        "name": "Ukraine",
        "names": ["ukraine", "ua", "ukraina"],
        "currency": "UAH",
        "default_timezone": "Europe/Kyiv",
        "languages": ["uk", "ru"],
    },
}

# Build reverse lookup: country name -> country code
_COUNTRY_NAME_TO_CODE: dict[str, str] = {}
for code, data in COUNTRY_DATA.items():
    for name in data["names"]:
        _COUNTRY_NAME_TO_CODE[name.lower()] = code


# =============================================================================
# Currency Data - ISO 4217 codes with symbols and formatting
# =============================================================================

CURRENCY_DATA: dict[str, dict[str, Any]] = {
    "EUR": {"symbol": "€", "name": "Euro", "decimal_places": 2, "symbol_before": True},
    "USD": {"symbol": "$", "name": "US Dollar", "decimal_places": 2, "symbol_before": True},
    "GBP": {"symbol": "£", "name": "British Pound", "decimal_places": 2, "symbol_before": True},
    "CHF": {"symbol": "CHF", "name": "Swiss Franc", "decimal_places": 2, "symbol_before": True},
    "SEK": {"symbol": "kr", "name": "Swedish Krona", "decimal_places": 2, "symbol_before": False},
    "NOK": {"symbol": "kr", "name": "Norwegian Krone", "decimal_places": 2, "symbol_before": False},
    "DKK": {"symbol": "kr", "name": "Danish Krone", "decimal_places": 2, "symbol_before": False},
    "PLN": {"symbol": "zł", "name": "Polish Zloty", "decimal_places": 2, "symbol_before": False},
    "CZK": {"symbol": "Kč", "name": "Czech Koruna", "decimal_places": 2, "symbol_before": False},
    "CAD": {"symbol": "C$", "name": "Canadian Dollar", "decimal_places": 2, "symbol_before": True},
    "AUD": {
        "symbol": "A$",
        "name": "Australian Dollar",
        "decimal_places": 2,
        "symbol_before": True,
    },
    "NZD": {
        "symbol": "NZ$",
        "name": "New Zealand Dollar",
        "decimal_places": 2,
        "symbol_before": True,
    },
    "JPY": {"symbol": "¥", "name": "Japanese Yen", "decimal_places": 0, "symbol_before": True},
    "CNY": {"symbol": "¥", "name": "Chinese Yuan", "decimal_places": 2, "symbol_before": True},
    "KRW": {"symbol": "₩", "name": "South Korean Won", "decimal_places": 0, "symbol_before": True},
    "INR": {"symbol": "₹", "name": "Indian Rupee", "decimal_places": 2, "symbol_before": True},
    "BRL": {"symbol": "R$", "name": "Brazilian Real", "decimal_places": 2, "symbol_before": True},
    "MXN": {"symbol": "MX$", "name": "Mexican Peso", "decimal_places": 2, "symbol_before": True},
    "ARS": {"symbol": "AR$", "name": "Argentine Peso", "decimal_places": 2, "symbol_before": True},
    "COP": {"symbol": "COL$", "name": "Colombian Peso", "decimal_places": 0, "symbol_before": True},
    "CLP": {"symbol": "CL$", "name": "Chilean Peso", "decimal_places": 0, "symbol_before": True},
    "HKD": {
        "symbol": "HK$",
        "name": "Hong Kong Dollar",
        "decimal_places": 2,
        "symbol_before": True,
    },
    "SGD": {"symbol": "S$", "name": "Singapore Dollar", "decimal_places": 2, "symbol_before": True},
    "TWD": {"symbol": "NT$", "name": "Taiwan Dollar", "decimal_places": 0, "symbol_before": True},
    "THB": {"symbol": "฿", "name": "Thai Baht", "decimal_places": 2, "symbol_before": True},
    "MYR": {
        "symbol": "RM",
        "name": "Malaysian Ringgit",
        "decimal_places": 2,
        "symbol_before": True,
    },
    "IDR": {
        "symbol": "Rp",
        "name": "Indonesian Rupiah",
        "decimal_places": 0,
        "symbol_before": True,
    },
    "PHP": {"symbol": "₱", "name": "Philippine Peso", "decimal_places": 2, "symbol_before": True},
    "VND": {"symbol": "₫", "name": "Vietnamese Dong", "decimal_places": 0, "symbol_before": False},
    "AED": {"symbol": "د.إ", "name": "UAE Dirham", "decimal_places": 2, "symbol_before": True},
    "SAR": {"symbol": "﷼", "name": "Saudi Riyal", "decimal_places": 2, "symbol_before": True},
    "ILS": {"symbol": "₪", "name": "Israeli Shekel", "decimal_places": 2, "symbol_before": True},
    "TRY": {"symbol": "₺", "name": "Turkish Lira", "decimal_places": 2, "symbol_before": True},
    "ZAR": {
        "symbol": "R",
        "name": "South African Rand",
        "decimal_places": 2,
        "symbol_before": True,
    },
    "EGP": {"symbol": "E£", "name": "Egyptian Pound", "decimal_places": 2, "symbol_before": True},
    "NGN": {"symbol": "₦", "name": "Nigerian Naira", "decimal_places": 2, "symbol_before": True},
    "KES": {"symbol": "KSh", "name": "Kenyan Shilling", "decimal_places": 2, "symbol_before": True},
    "MAD": {
        "symbol": "د.م.",
        "name": "Moroccan Dirham",
        "decimal_places": 2,
        "symbol_before": False,
    },
    "RUB": {"symbol": "₽", "name": "Russian Ruble", "decimal_places": 2, "symbol_before": False},
    "UAH": {
        "symbol": "₴",
        "name": "Ukrainian Hryvnia",
        "decimal_places": 2,
        "symbol_before": False,
    },
}

# Build reverse lookup: symbol -> currency code
_SYMBOL_TO_CURRENCY: dict[str, str] = {}
for code, data in CURRENCY_DATA.items():
    symbol = data["symbol"]
    if symbol not in _SYMBOL_TO_CURRENCY:
        _SYMBOL_TO_CURRENCY[symbol] = code


# =============================================================================
# Street Type Indicators by Language (for address parsing)
# =============================================================================

STREET_INDICATORS: dict[str, frozenset[str]] = {
    "en": frozenset(
        {
            "street",
            "st",
            "road",
            "rd",
            "avenue",
            "ave",
            "boulevard",
            "blvd",
            "lane",
            "ln",
            "drive",
            "dr",
            "court",
            "ct",
            "place",
            "pl",
            "way",
            "circle",
            "square",
            "terrace",
            "highway",
            "hwy",
            "parkway",
        }
    ),
    "nl": frozenset(
        {
            "straat",
            "weg",
            "laan",
            "plein",
            "kade",
            "gracht",
            "singel",
            "baan",
            "dreef",
            "pad",
            "steeg",
            "dijk",
            "plantsoen",
        }
    ),
    "de": frozenset(
        {
            "straße",
            "strasse",
            "str",
            "weg",
            "allee",
            "platz",
            "ring",
            "gasse",
            "damm",
            "ufer",
            "promenade",
            "chaussee",
        }
    ),
    "fr": frozenset(
        {
            "rue",
            "avenue",
            "boulevard",
            "place",
            "chemin",
            "route",
            "allée",
            "passage",
            "impasse",
            "quai",
            "cours",
            "esplanade",
        }
    ),
    "es": frozenset(
        {
            "calle",
            "avenida",
            "paseo",
            "plaza",
            "camino",
            "carretera",
            "via",
            "ronda",
            "travesia",
            "glorieta",
            "pasaje",
        }
    ),
    "it": frozenset(
        {
            "via",
            "viale",
            "piazza",
            "corso",
            "strada",
            "vicolo",
            "largo",
            "lungotevere",
            "lungarno",
        }
    ),
    "pt": frozenset(
        {
            "rua",
            "avenida",
            "praca",
            "estrada",
            "travessa",
            "largo",
            "alameda",
            "rodovia",
        }
    ),
    "ja": frozenset({"通り", "道", "町", "丁目", "番地", "号"}),
    "ko": frozenset({"로", "길", "동", "가"}),
    "zh": frozenset({"路", "街", "道", "巷", "弄"}),
}

# Combined set of all street indicators for quick lookup
ALL_STREET_INDICATORS = frozenset().union(*STREET_INDICATORS.values())


# =============================================================================
# Articles by Language (for name normalization)
# =============================================================================

ARTICLES: dict[str, frozenset[str]] = {
    "en": frozenset({"the", "a", "an"}),
    "nl": frozenset({"de", "het", "'t", "een"}),
    "de": frozenset({"der", "die", "das", "ein", "eine"}),
    "fr": frozenset({"le", "la", "les", "l'", "un", "une", "des"}),
    "es": frozenset({"el", "la", "los", "las", "un", "una", "unos", "unas"}),
    "it": frozenset({"il", "lo", "la", "i", "gli", "le", "un", "uno", "una"}),
    "pt": frozenset({"o", "a", "os", "as", "um", "uma"}),
}

# Combined set of all articles
ALL_ARTICLES = frozenset().union(*ARTICLES.values())


# =============================================================================
# Weekday Names by Language (for recurrence detection)
# =============================================================================

WEEKDAY_NAMES: dict[str, dict[str, int]] = {
    "en": {
        "monday": 0,
        "tuesday": 1,
        "wednesday": 2,
        "thursday": 3,
        "friday": 4,
        "saturday": 5,
        "sunday": 6,
    },
    "nl": {
        "maandag": 0,
        "dinsdag": 1,
        "woensdag": 2,
        "donderdag": 3,
        "vrijdag": 4,
        "zaterdag": 5,
        "zondag": 6,
    },
    "de": {
        "montag": 0,
        "dienstag": 1,
        "mittwoch": 2,
        "donnerstag": 3,
        "freitag": 4,
        "samstag": 5,
        "sonntag": 6,
    },
    "fr": {
        "lundi": 0,
        "mardi": 1,
        "mercredi": 2,
        "jeudi": 3,
        "vendredi": 4,
        "samedi": 5,
        "dimanche": 6,
    },
    "es": {
        "lunes": 0,
        "martes": 1,
        "miércoles": 2,
        "miercoles": 2,
        "jueves": 3,
        "viernes": 4,
        "sábado": 5,
        "sabado": 5,
        "domingo": 6,
    },
    "it": {
        "lunedì": 0,
        "lunedi": 0,
        "martedì": 1,
        "martedi": 1,
        "mercoledì": 2,
        "mercoledi": 2,
        "giovedì": 3,
        "giovedi": 3,
        "venerdì": 4,
        "venerdi": 4,
        "sabato": 5,
        "domenica": 6,
    },
    "pt": {
        "segunda-feira": 0,
        "segunda": 0,
        "terça-feira": 1,
        "terca": 1,
        "quarta-feira": 2,
        "quarta": 2,
        "quinta-feira": 3,
        "quinta": 3,
        "sexta-feira": 4,
        "sexta": 4,
        "sábado": 5,
        "sabado": 5,
        "domingo": 6,
    },
    "ja": {
        "月曜日": 0,
        "火曜日": 1,
        "水曜日": 2,
        "木曜日": 3,
        "金曜日": 4,
        "土曜日": 5,
        "日曜日": 6,
    },
    "ko": {
        "월요일": 0,
        "화요일": 1,
        "수요일": 2,
        "목요일": 3,
        "금요일": 4,
        "토요일": 5,
        "일요일": 6,
    },
    "zh": {
        "星期一": 0,
        "星期二": 1,
        "星期三": 2,
        "星期四": 3,
        "星期五": 4,
        "星期六": 5,
        "星期日": 6,
        "周日": 6,
    },
}

# Build reverse lookup: weekday name -> (language, weekday_number)
_WEEKDAY_LOOKUP: dict[str, int] = {}
for _lang, weekdays in WEEKDAY_NAMES.items():
    for name, num in weekdays.items():
        _WEEKDAY_LOOKUP[name.lower()] = num

# Combined set of all weekday names for quick lookup
ALL_WEEKDAY_NAMES = frozenset(_WEEKDAY_LOOKUP.keys())


# =============================================================================
# Month Names by Language (for date detection)
# =============================================================================

MONTH_NAMES: dict[str, frozenset[str]] = {
    "en": frozenset(
        {
            "january",
            "february",
            "march",
            "april",
            "may",
            "june",
            "july",
            "august",
            "september",
            "october",
            "november",
            "december",
        }
    ),
    "nl": frozenset(
        {
            "januari",
            "februari",
            "maart",
            "april",
            "mei",
            "juni",
            "juli",
            "augustus",
            "september",
            "oktober",
            "november",
            "december",
        }
    ),
    "fr": frozenset(
        {
            "janvier",
            "février",
            "fevrier",
            "mars",
            "avril",
            "mai",
            "juin",
            "juillet",
            "août",
            "aout",
            "septembre",
            "octobre",
            "novembre",
            "décembre",
            "decembre",
        }
    ),
    "de": frozenset(
        {
            "januar",
            "februar",
            "märz",
            "marz",
            "april",
            "mai",
            "juni",
            "juli",
            "august",
            "september",
            "oktober",
            "november",
            "dezember",
        }
    ),
    "es": frozenset(
        {
            "enero",
            "febrero",
            "marzo",
            "abril",
            "mayo",
            "junio",
            "julio",
            "agosto",
            "septiembre",
            "octubre",
            "noviembre",
            "diciembre",
        }
    ),
    "it": frozenset(
        {
            "gennaio",
            "febbraio",
            "marzo",
            "aprile",
            "maggio",
            "giugno",
            "luglio",
            "agosto",
            "settembre",
            "ottobre",
            "novembre",
            "dicembre",
        }
    ),
    "pt": frozenset(
        {
            "janeiro",
            "fevereiro",
            "março",
            "marco",
            "abril",
            "maio",
            "junho",
            "julho",
            "agosto",
            "setembro",
            "outubro",
            "novembro",
            "dezembro",
        }
    ),
}

# Combined set of all month names for quick lookup
ALL_MONTH_NAMES = frozenset().union(*MONTH_NAMES.values())


# =============================================================================
# Recurrence Keywords by Language
# =============================================================================

RECURRENCE_KEYWORDS: dict[str, dict[str, str]] = {
    "en": {"every": "every", "weekly": "weekly", "bi-weekly": "bi-weekly", "monthly": "monthly"},
    "nl": {"elke": "every", "iedere": "every", "wekelijks": "weekly", "maandelijks": "monthly"},
    "de": {"jeden": "every", "jede": "every", "wöchentlich": "weekly", "monatlich": "monthly"},
    "fr": {"chaque": "every", "tous les": "every", "hebdomadaire": "weekly", "mensuel": "monthly"},
    "es": {"cada": "every", "todos los": "every", "semanal": "weekly", "mensual": "monthly"},
    "it": {"ogni": "every", "settimanale": "weekly", "mensile": "monthly"},
    "pt": {"cada": "every", "todo": "every", "semanal": "weekly", "mensal": "monthly"},
}

# Build combined recurrence keyword lookup
_RECURRENCE_LOOKUP: dict[str, str] = {}
for _lang, keywords in RECURRENCE_KEYWORDS.items():
    for keyword, normalized in keywords.items():
        _RECURRENCE_LOOKUP[keyword.lower()] = normalized


# =============================================================================
# Public API Functions
# =============================================================================

DEFAULT_UNKNOWN_COUNTRY_CURRENCY = "USD"
DEFAULT_UNKNOWN_COUNTRY_TIMEZONE = "UTC"


def get_country_code(name_or_code: str) -> str | None:
    """
    Get ISO country code from country name or code.

    @param name_or_code: Country name in any language or ISO code
    @return: ISO 3166-1 alpha-2 country code or None
    """
    upper = name_or_code.strip().upper()
    if upper in COUNTRY_DATA:
        return upper

    return _COUNTRY_NAME_TO_CODE.get(name_or_code.strip().lower())


def get_currency_for_country(country_code: str) -> str | None:
    """
    Get default currency for a country.

    @param country_code: ISO 3166-1 alpha-2 country code
    @return: ISO 4217 currency code or None if country is unknown
    """
    country = COUNTRY_DATA.get(country_code.upper())
    if country:
        return country["currency"]
    return None


def get_timezone_for_country(country_code: str) -> str | None:
    """
    Get default timezone for a country.

    @param country_code: ISO 3166-1 alpha-2 country code
    @return: IANA timezone string or None if country is unknown
    """
    country = COUNTRY_DATA.get(country_code.upper())
    if country:
        return country["default_timezone"]
    return None


def get_currency_for_country_or_default(
    country_code: str,
    *,
    default_currency: str = DEFAULT_UNKNOWN_COUNTRY_CURRENCY,
) -> str:
    """
    Get country currency with an explicit caller-provided fallback boundary.

    @param country_code: ISO 3166-1 alpha-2 country code
    @param default_currency: Currency to use when country is unknown
    @return: ISO 4217 currency code
    """
    return get_currency_for_country(country_code) or default_currency


def get_timezone_for_country_or_default(
    country_code: str,
    *,
    default_timezone: str = DEFAULT_UNKNOWN_COUNTRY_TIMEZONE,
) -> str:
    """
    Get country timezone with an explicit caller-provided fallback boundary.

    @param country_code: ISO 3166-1 alpha-2 country code
    @param default_timezone: Timezone to use when country is unknown
    @return: IANA timezone string
    """
    return get_timezone_for_country(country_code) or default_timezone


def get_currency_symbol(currency_code: str) -> str:
    """
    Get symbol for a currency code.

    @param currency_code: ISO 4217 currency code
    @return: Currency symbol (returns code if symbol not found)
    """
    currency = CURRENCY_DATA.get(currency_code.upper())
    if currency:
        return currency["symbol"]
    return currency_code


def get_currency_from_symbol(symbol: str) -> str | None:
    """
    Get currency code from symbol.

    @param symbol: Currency symbol
    @return: ISO 4217 currency code or None
    """
    return _SYMBOL_TO_CURRENCY.get(symbol)


def normalize_country_name(text: str) -> str | None:
    """
    Normalize a country name to standard form.

    @param text: Country name in any language
    @return: Standardized country name or None if not recognized
    """
    code = get_country_code(text)
    if code:
        return COUNTRY_DATA[code]["name"]
    return None


def is_country_name(text: str) -> bool:
    """
    Check if text is a recognized country name.

    @param text: Text to check
    @return: True if text is a recognized country name
    """
    return get_country_code(text) is not None


def get_country_names_set() -> frozenset[str]:
    """
    Get set of all recognized country names (lowercased).

    @return: Frozenset of country names
    """
    return frozenset(_COUNTRY_NAME_TO_CODE.keys())


def get_street_indicators(language: str | None = None) -> frozenset[str]:
    """
    Get street type indicators for a language.

    @param language: ISO 639-1 language code (None for all languages)
    @return: Frozenset of street indicator words
    """
    if language:
        return STREET_INDICATORS.get(language, frozenset())
    return ALL_STREET_INDICATORS


def get_articles(language: str | None = None) -> frozenset[str]:
    """
    Get articles for a language.

    @param language: ISO 639-1 language code (None for all languages)
    @return: Frozenset of articles
    """
    if language:
        return ARTICLES.get(language, frozenset())
    return ALL_ARTICLES


def get_weekday_number(name: str) -> int | None:
    """
    Get weekday number (0=Monday) from weekday name in any language.

    @param name: Weekday name in any supported language
    @return: Weekday number (0-6) or None if not recognized
    """
    return _WEEKDAY_LOOKUP.get(name.lower())


def normalize_recurrence_keyword(keyword: str) -> str | None:
    """
    Normalize recurrence keyword to English.

    @param keyword: Recurrence keyword in any supported language
    @return: Normalized English keyword or None if not recognized
    """
    return _RECURRENCE_LOOKUP.get(keyword.lower())


def get_all_country_codes() -> list[str]:
    """
    Get list of all supported country codes.

    @return: List of ISO 3166-1 alpha-2 country codes
    """
    return list(COUNTRY_DATA.keys())


def get_all_currency_codes() -> list[str]:
    """
    Get list of all supported currency codes.

    @return: List of ISO 4217 currency codes
    """
    return list(CURRENCY_DATA.keys())


# =============================================================================
# Exports
# =============================================================================

__all__ = [
    # Data
    "COUNTRY_DATA",
    "CURRENCY_DATA",
    "STREET_INDICATORS",
    "ALL_STREET_INDICATORS",
    "ARTICLES",
    "ALL_ARTICLES",
    "WEEKDAY_NAMES",
    "ALL_WEEKDAY_NAMES",
    "MONTH_NAMES",
    "ALL_MONTH_NAMES",
    "RECURRENCE_KEYWORDS",
    "DEFAULT_UNKNOWN_COUNTRY_CURRENCY",
    "DEFAULT_UNKNOWN_COUNTRY_TIMEZONE",
    # Functions
    "get_country_code",
    "get_currency_for_country",
    "get_currency_for_country_or_default",
    "get_timezone_for_country",
    "get_timezone_for_country_or_default",
    "get_currency_symbol",
    "get_currency_from_symbol",
    "normalize_country_name",
    "is_country_name",
    "get_country_names_set",
    "get_street_indicators",
    "get_articles",
    "get_weekday_number",
    "normalize_recurrence_keyword",
    "get_all_country_codes",
    "get_all_currency_codes",
]
