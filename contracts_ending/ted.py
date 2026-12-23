"""Public contracts that are about to end, read from the award notices in TED.

TED (Tenders Electronic Daily, https://ted.europa.eu) is the EU's procurement journal. Its search API is public:
no key, no login. This module asks it for contract award notices, works out when each contract ends, and keeps
the ones that end soon. It uses the Python standard library only.

    from contracts_ending import find_contracts
    result = find_contracts("DEU", region="DEC", months=12)
    for contract in result.contracts:
        print(contract["end"], contract["buyer"], contract["subject"])

Data: TED, (c) European Union. Name the source when you reuse it.
"""
from __future__ import annotations

import datetime
import http.client
import json
import logging
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple, Union

log = logging.getLogger("contracts_ending")

API_URL = "https://api.ted.europa.eu/v3/notices/search"
NOTICE_URL = "https://ted.europa.eu/%s/notice/-/detail/%s"
USER_AGENT = "contracts-ending/0.1 (+https://gammashift.lu/tools/)"
SOURCE = "TED (Tenders Electronic Daily, https://ted.europa.eu), © European Union"

MIN_INTERVAL = 2.5        # seconds between two requests; a client can wait longer, never shorter
PAGE_SIZE = 250           # the most the API returns per request
DEFAULT_MAX_PAGES = 40    # 10,000 notices, about two to three minutes
DEFAULT_SINCE = datetime.date(2024, 1, 1)   # notices before 2024 rarely state a duration in a usable field
MIN_DAYS = 180            # a contract shorter than this, outside a framework agreement, is a one-off job
NO_PLACE = ("00", "anyw", "anyw-eea")   # what TED carries as place of performance when a notice names none

FIELDS = ["publication-number", "publication-date", "buyer-name", "buyer-country", "buyer-city",
          "place-of-performance", "contract-nature", "classification-cpv", "main-classification-proc",
          "title-proc", "title-lot", "winner-name", "winner-person", "total-value", "total-value-cur",
          "contract-conclusion-date", "contract-duration-start-date-lot", "contract-duration-end-date-lot",
          "contract-duration-period-lot", "duration-period-value-lot", "duration-period-unit-lot",
          "renewal-maximum-lot", "framework-agreement-lot", "identifier-lot"]

# A contractor name is kept only if it carries a company form or is plainly an institution. ORG_UPPER and ORG_ANY
# decide that; a name that matches neither is treated as a possible natural person and left out.
ORG_UPPER = re.compile(r"(?<![A-Za-zÀ-ÿ])(SA|SE|AG|KG|AB|AS|NV|BV|EG|UG|SAS|SASU|SARL|SRL|SPRL|SNC|SCRL|SCOP|EURL|GIE|PLC|LLC|ASBL|VZW|OHG|KGAA)(?![A-Za-zÀ-ÿ])")
ORG_ANY = re.compile(r"(gmbh|mbh\b|s\.\s?a\.|s\.\s?à\s?r\.\s?l|s\.\s?a\s?r\.\s?l|sàrl|s\.\s?a\.\s?s|s\.\s?r\.\s?l|b\.\s?v\.|n\.\s?v\.|e\.\s?v\.|\bltd\b|limited|\binc\b|& co|gesellschaft|société|societe|stiftung|stichting|verein\b|verband|genossenschaft|coopérative|association|universit|institut|hochschule|\bgroupe?\b|holding|\bbank\b|banque|stadtwerke|deutschland|france\b|belgium|belgique|luxembourg|europe\b|international)", re.I)

# Checked first, and stronger than the two patterns above: the legal form of a sole trader (e.K., Inh., EI, EIRL,
# eenmanszaak ...) or of a partnership named after its members (GbR, maatschap). Such a name is, or contains, the
# name of a natural person, so it is never given out, whatever else it contains. The short forms must stand
# alone: "e.K." or "e.U." inside a dotted acronym, and "EI" next to a dot or a hyphen, are something else.
ORG_NOT = re.compile(r"(\be?gbr\b|(?<![.\w])e\.\s?k(?:fm|fr)?\b(?!\.\w)|(?<![.\w])e\.\s?u\.(?![\w.]|\s?\w\.)|\binh\.|\binhaber(?:in)?\b|einzelunternehm|einzelfirma|entreprise individuelle|entrepreneur individuel|eenmanszaak|\bmaatschap\b|ditta individuale|impresa individuale)", re.I)
ORG_NOT_UPPER = re.compile(r"(?<![A-Za-zÀ-ÿ.\-])(EI|EIRL)(?![A-Za-zÀ-ÿ.\-])")

# Checked second: a name field that lists several parties ("Example SARL / Firstname Lastname", "Example GmbH,
# Firstname Lastname", a consortium of a firm and two named people). The parties are separated by " / ", ";", " | "
# or ", ". If one of them has no company form and reads like a person's name (two or three capitalised words, none
# of them a word that belongs to a business), the whole field is left out. A field is never cut down to its "good"
# parts: half a consortium is a wrong name. A leading word for a consortium (Groupement, ARGE ...) and a role in
# brackets ("(mandataire)") are set aside before the words are counted.
PARTY_SEP = re.compile(r"\s/\s|;|\s\|\s|,\s")
PARTY_LEAD = re.compile(r"^(groupement|grpt|arge|bietergemeinschaft|bige|consortium|soci[eé]t[eé] momentan[eé]e|sm|a\.?m\.?)\s+", re.I)
PARTY_ROLE = re.compile(r"\((?:mandataire|co-?traitant|federführend|lead)\)", re.I)
# A word of a person's name: "Firstname", "Jean-Pierre", "O'Example". Not "Hoch-" and not "Asphalt-und".
PARTY_WORD = re.compile(r"^[A-ZÀ-Ý][A-Za-zà-ÿ'’]+(?:-[A-ZÀ-Ý][A-Za-zà-ÿ'’]+)*$")
# Words that end like a trade ("Gebäudetechnik", "Straßenbau") or name a branch, a department or a compass point
# are not part of a person's name: "Example GmbH, Niederlassung Beispielstadt" stays.
TRADE_END = re.compile(r"(bau|technik|services?|handel|zentrum|dienste?|betriebe?|verwaltung|planung|logistik|reinigung|beratung|consult(ing)?|systeme|gesellschaft)$", re.I)
NOT_A_NAME = frozenset("""niederlassung zweigniederlassung agence agency etablissement établissement division branch bereich
    direktion standort fachbereich betriebsstätte akademie gruppe group büro bureau studio atelier hotel verkauf werkstätten
    département departement abteilung office region région architectes architekten architects ingenieure ingénieurs consulting
    service services travaux solutions technologies scientific systems systèmes systeme nord sud süd est ouest west ost mitte""".split())

DAYS = {"DAY": 1, "WEEK": 7, "MONTH": 30.44, "YEAR": 365.25}
# The keys of a contract in the list, in the order they are written out.
COLUMNS = ["end", "end_is_estimate", "days_left", "buyer", "buyer_city", "buyer_country", "subject",
           "subject_language", "contract_type", "cpv", "place_of_performance", "contractors",
           "contractors_not_named", "value", "currency", "start", "start_is_estimate", "end_dates", "renewals",
           "framework_agreement", "lots", "publication_number", "publication_date", "url"]
LANG_ORDER = ("eng", "fra", "deu", "nld", "ita")   # when a text comes in several languages, take the first of these

# Country codes as TED writes them (ISO 3166-1 alpha-3), by the two-letter code people often type instead.
ALPHA3 = {"AT": "AUT", "BE": "BEL", "BG": "BGR", "HR": "HRV", "CY": "CYP", "CZ": "CZE", "DK": "DNK", "EE": "EST",
          "FI": "FIN", "FR": "FRA", "DE": "DEU", "GR": "GRC", "EL": "GRC", "HU": "HUN", "IE": "IRL", "IT": "ITA",
          "LV": "LVA", "LT": "LTU", "LU": "LUX", "MT": "MLT", "NL": "NLD", "PL": "POL", "PT": "PRT", "RO": "ROU",
          "SK": "SVK", "SI": "SVN", "ES": "ESP", "SE": "SWE", "IS": "ISL", "LI": "LIE", "NO": "NOR", "CH": "CHE",
          "GB": "GBR", "UK": "GBR"}
COUNTRY_CODES = frozenset(ALPHA3.values())
# Languages of the TED website, for links to a notice.
SITE_LANGUAGES = ("bg", "es", "cs", "da", "de", "et", "el", "en", "fr", "ga", "hr", "it", "lv", "lt", "hu", "mt",
                  "nl", "pl", "pt", "ro", "sk", "sl", "fi", "sv")

_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]")
_PUBLICATION_NUMBER = re.compile(r"\d{1,8}-\d{4}")


class TedError(Exception):
    """The TED API could not be reached, refused the request, or answered with something unreadable."""


# ---------- what the caller asks for ----------
def check_country(country: str) -> str:
    """'deu' -> 'DEU'. TED uses three-letter country codes; anything else raises ValueError."""
    code = str(country or "").strip().upper()
    if re.fullmatch(r"[A-Z]{3}", code):
        return code
    hint = ' Did you mean "%s"?' % ALPHA3[code] if code in ALPHA3 else ""
    raise ValueError('"%s" is not a three-letter country code. TED uses ISO 3166-1 alpha-3 codes such as DEU, '
                     "FRA, BEL, NLD or LUX.%s" % (country, hint))


def _list(value: Union[None, str, Iterable[str]]) -> List[str]:
    if value is None:
        return []
    if isinstance(value, str):
        value = value.split(",")
    return [str(item).strip() for item in value if str(item).strip()]


def check_regions(region: Union[None, str, Iterable[str]]) -> List[str]:
    """'dec' or 'DEC,DEB' -> ['DEC', 'DEB']. A NUTS code is two letters followed by one to three letters or digits."""
    codes = [code.upper() for code in _list(region)]
    for code in codes:
        if not re.fullmatch(r"[A-Z]{2}[A-Z0-9]{1,3}", code):
            raise ValueError('"%s" is not a NUTS region code. Examples: DEC (Saarland), FRF3 (Lorraine), BE3 '
                             "(Wallonia), NL33 (Zuid-Holland)." % code)
    return codes


def check_cpv(cpv: Union[None, str, Iterable[str]]) -> List[str]:
    """'72, 48' -> ['72', '48']. A CPV prefix is the first two to eight digits of a CPV code."""
    prefixes = []
    for item in _list(cpv):
        digits = re.sub(r"-\d$", "", item)   # a full code may come with its check digit: 72000000-5
        if not re.fullmatch(r"\d{2,8}", digits):
            raise ValueError('"%s" is not a CPV code prefix. Give the first two to eight digits of a CPV code, '
                             "for example 72 (IT services) or 9091 (cleaning services)." % item)
        prefixes.append(digits)
    return prefixes


def check_date(value: Union[str, datetime.date]) -> datetime.date:
    if isinstance(value, datetime.date):
        return value
    try:
        return datetime.date.fromisoformat(str(value).strip())
    except ValueError:
        raise ValueError('"%s" is not a date. Write it as YYYY-MM-DD, for example 2024-01-01.' % value)


def build_query(country: str, region: Union[None, str, Iterable[str]] = None,
                cpv: Union[None, str, Iterable[str]] = None,
                since: Union[str, datetime.date] = DEFAULT_SINCE) -> str:
    """The TED expert-search query for the award notices of one country.

    country: the contract is performed in that country, or the buyer is based there and the notice names no
    place of performance (TED then carries 00, "anyw" or "anyw-eea" in the field). region: where the contract
    is performed; with a region, a notice that names no place is not found. cpv: what is bought.
    Every value is checked before it goes into the query, so nothing else can be slipped into it.
    """
    code = check_country(country)
    parts = ["form-type = result",
             "(place-of-performance IN (%s) OR (buyer-country = %s AND place-of-performance IN (%s)))"
             % (code, code, " ".join(NO_PLACE))]
    regions = check_regions(region)
    if regions:
        parts.append("place-of-performance IN (%s)" % " ".join(regions))
    prefixes = check_cpv(cpv)
    if prefixes:
        parts.append("classification-cpv IN (%s)" % " ".join(p if len(p) == 8 else p + "*" for p in prefixes))
    parts.append("publication-date >= %s" % check_date(since).strftime("%Y%m%d"))
    # Newest first. The publication number is unique, which the API's scroll mode needs: sorted by date alone,
    # it loses notices that share a date across a page boundary.
    return " AND ".join(parts) + " SORT BY publication-number DESC"


def notice_url(publication_number: str, language: str = "en") -> str:
    """The address of a notice on the TED website, from its publication number (for example 796747-2025)."""
    number = str(publication_number or "").strip()
    if not _PUBLICATION_NUMBER.fullmatch(number):
        raise ValueError('"%s" is not a TED publication number. It looks like 796747-2025: a number, a hyphen '
                         "and the year." % publication_number)
    lang = str(language or "en").strip().lower()
    if lang not in SITE_LANGUAGES:
        raise ValueError('"%s" is not a language of the TED website. Use a two-letter code such as en, fr or de.'
                         % language)
    return NOTICE_URL % (lang, number)


# ---------- talking to the API ----------
class TedClient:
    """Sends search requests to the TED API, slowly.

    At least 2.5 seconds pass between two requests. HTTP 429, 5xx and network errors are tried again after a
    growing pause; any other error stops the run with a TedError.
    """

    def __init__(self, min_interval: float = MIN_INTERVAL, max_retries: int = 4, timeout: float = 60,
                 opener: Optional[Callable[..., Any]] = None, sleep: Callable[[float], None] = time.sleep,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.min_interval = max(MIN_INTERVAL, float(min_interval))
        self.max_retries = max(0, int(max_retries))
        self.timeout = timeout
        self._open = opener or urllib.request.urlopen
        self._sleep = sleep
        self._clock = clock
        self._last: Optional[float] = None   # when the previous request ended
        self.requests = 0

    def _pace(self) -> None:
        if self._last is not None:
            wait = self.min_interval - (self._clock() - self._last)
            if wait > 0:
                self._sleep(wait)

    def search(self, query: str, token: Optional[str] = None, limit: int = PAGE_SIZE) -> Dict[str, Any]:
        """One page of results. Pass the token of the previous page to get the next one."""
        body: Dict[str, Any] = {"query": query, "fields": FIELDS, "limit": limit, "paginationMode": "ITERATION"}
        if token:
            body["iterationNextToken"] = token
        data = json.dumps(body).encode("utf-8")
        headers = {"User-Agent": USER_AGENT, "Content-Type": "application/json", "Accept": "application/json"}
        attempt = 0
        while True:
            self._pace()
            self.requests += 1
            problem, pause = "", 5.0
            try:
                request = urllib.request.Request(API_URL, data=data, headers=headers)
                with self._open(request, timeout=self.timeout) as response:
                    answer = json.loads(response.read().decode("utf-8"))
                if not isinstance(answer, dict):
                    raise ValueError("not a JSON object")
                if answer.get("timedOut"):
                    problem = "the search timed out on the server"
                else:
                    self._last = self._clock()
                    return answer
            except urllib.error.HTTPError as error:
                detail = _error_text(error)
                if error.code == 429:
                    problem, pause = "HTTP 429 (too many requests)", 30.0
                    pause = max(pause, _retry_after(error))
                elif error.code >= 500:
                    problem = "HTTP %d" % error.code
                elif error.code == 400:
                    self._last = self._clock()
                    raise TedError("TED rejected the query: %s" % (detail or "HTTP 400"))
                else:
                    self._last = self._clock()
                    raise TedError("TED answered HTTP %d%s" % (error.code, ": " + detail if detail else ""))
            except (urllib.error.URLError, http.client.HTTPException, OSError) as error:   # no connection, timeout
                problem = "no answer (%s)" % (getattr(error, "reason", None) or error)
            except ValueError as error:   # the body was not the JSON we expect
                problem = "unreadable answer (%s)" % error
            self._last = self._clock()
            if attempt >= self.max_retries:
                raise TedError("The TED API did not answer properly after %d tries: %s." % (attempt + 1, problem))
            pause = min(300.0, pause * 2 ** attempt)
            log.warning("TED: %s. Waiting %d seconds before trying again.", problem, pause)
            self._sleep(pause)
            attempt += 1

    def fetch(self, query: str, max_pages: int = DEFAULT_MAX_PAGES,
              page_size: int = PAGE_SIZE) -> Tuple[List[Dict[str, Any]], int, bool]:
        """All notices matching the query, newest first, up to max_pages pages.

        Returns (notices, number of notices that match, whether all of them were read).
        """
        if max_pages < 1:
            raise ValueError("max_pages must be at least 1.")
        notices: Dict[str, Dict[str, Any]] = {}   # by publication number: no notice twice
        total, token = 0, None
        for page in range(1, max_pages + 1):
            answer = self.search(query, token, page_size)
            batch = answer.get("notices") or []
            for notice in batch:
                if isinstance(notice, dict) and notice.get("publication-number"):
                    notices.setdefault(str(notice["publication-number"]), notice)
            total = max(int(answer.get("totalNoticeCount") or 0), len(notices))
            token = answer.get("iterationNextToken")
            log.info("TED: page %d, %d of %d notices read.", page, len(notices), total)
            if len(batch) < page_size or not token or len(notices) >= total:
                break
        return list(notices.values()), total, len(notices) >= total


def _retry_after(error: urllib.error.HTTPError) -> float:
    try:
        return min(300.0, float(error.headers.get("Retry-After", "")))
    except (AttributeError, TypeError, ValueError):
        return 0.0


def _error_text(error: urllib.error.HTTPError) -> str:
    """The API explains a refused query in a JSON body: return its message, shortened."""
    try:
        raw = error.read().decode("utf-8", "replace")
    except Exception:  # noqa: BLE001 - the explanation is optional
        return ""
    try:
        body = json.loads(raw)
        raw = str(body.get("message") or body.get("error") or raw) if isinstance(body, dict) else raw
    except ValueError:
        pass
    return _text(raw)[:300]


# ---------- reading one notice ----------
def _lang(value: Any) -> str:
    """Which language of a {language: text} field to use."""
    if not isinstance(value, dict) or not value:
        return ""
    return next((k for k in LANG_ORDER if k in value), next(iter(value)))


def _first(value: Any) -> Any:
    """Notice fields come as a value, a list, or {language: value or list}."""
    if isinstance(value, dict):
        value = value.get(_lang(value))
    if isinstance(value, list):
        value = value[0] if value else None
    return value


def _all(value: Any) -> List[Any]:
    if isinstance(value, dict):
        value = value.get(_lang(value))
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def _text(value: Any) -> str:
    """One line of plain text: no line breaks, no control characters."""
    return " ".join(_CONTROL.sub(" ", str(value if value is not None else "")).split())


def _day(value: Any) -> Optional[str]:
    """'2026-11-25+01:00' -> '2026-11-25'. None if the value is not a real date."""
    if not isinstance(value, str) or len(value) < 10:
        return None
    try:
        return datetime.date.fromisoformat(value[:10]).isoformat()
    except ValueError:
        return None


def _days(notice: Dict[str, Any], name: str) -> List[str]:
    return sorted({d for d in (_day(x) for x in _all(notice.get(name))) if d})


def _has_company_form(text: str) -> bool:
    return bool(ORG_UPPER.search(text) or ORG_ANY.search(text))


def _reads_like_a_person(party: str) -> bool:
    """One party of a name field that lists several: two or three capitalised words, none of them a business word."""
    words = PARTY_LEAD.sub("", PARTY_ROLE.sub("", party).strip()).split()
    if not 2 <= len(words) <= 3 or (words[0].isupper() and len(words[0]) <= 3):   # "IB Beispielstadt": an acronym leads
        return False
    return all(PARTY_WORD.match(w) and w.lower() not in NOT_A_NAME and not TRADE_END.search(w) for w in words)


def is_organisation(name: str) -> bool:
    """True when a contractor name may be given out: it carries a company form or is plainly an institution.

    False for every other name; always False for a sole trader or a partnership named after its members; and
    False for a field that lists several parties when one of them reads like a person's name.
    The rule is a heuristic that errs on the side of leaving a name out.
    """
    if ORG_NOT.search(name) or ORG_NOT_UPPER.search(name):
        return False
    parties = [x.strip() for x in PARTY_SEP.split(name) if x.strip()]
    if len(parties) > 1 and any(_reads_like_a_person(x) for x in parties if not _has_company_form(x)):
        return False
    return _has_company_form(name)


def _durations(notice: Dict[str, Any]) -> List[float]:
    """The stated length of each lot, in days."""
    pairs = [(d.get("value"), d.get("unit")) for d in _all(notice.get("contract-duration-period-lot"))
             if isinstance(d, dict)]
    if not pairs:   # the same information as two separate lists
        pairs = list(zip(_all(notice.get("duration-period-value-lot")), _all(notice.get("duration-period-unit-lot"))))
    days = []
    for value, unit in pairs:
        unit = str(unit or "").upper()
        try:
            length = float(value) * DAYS[unit[:-1] if unit.endswith("S") else unit]   # some notices say MONTHS
        except (KeyError, TypeError, ValueError):
            continue
        if length > 0:
            days.append(length)
    return days


def parse_notice(notice: Dict[str, Any], language: str = "en") -> Dict[str, Any]:
    """One award notice as the API returns it -> a plain dict.

    end_dates holds the end date of every lot, soonest first. They are the dates the notice states; if it states
    none, they are worked out from the stated duration, counted from the start date (or, if the notice gives no
    start date, from the day the contract was concluded, or else from the day the notice was published), and
    end_is_estimate is True. A notice with neither an end date nor a duration has an empty end_dates.

    contractors holds only names that are clearly organisations (see is_organisation). If the notice marks a
    winner as a natural person, it holds nothing. contractors_not_named counts the names left out.
    """
    number = _text(notice.get("publication-number"))
    published = _day(notice.get("publication-date"))
    title = notice.get("title-proc") or notice.get("title-lot") or {}

    starts = _days(notice, "contract-duration-start-date-lot")
    concluded = _days(notice, "contract-conclusion-date")
    start = (starts or concluded or [published])[0]
    ends = _days(notice, "contract-duration-end-date-lot")
    estimate = False
    if not ends and start:
        begin = datetime.date.fromisoformat(start)
        for length in _durations(notice):
            try:
                ends.append((begin + datetime.timedelta(days=round(length))).isoformat())
            except OverflowError:   # a duration of thousands of years
                continue
        ends = sorted(set(ends))
        estimate = True
    ends = [e for e in ends if "2000-01-01" < e < "2100-01-01"]
    estimate = estimate and bool(ends)

    names: List[str] = []
    for name in _all(notice.get("winner-name")):
        name = _text(name)
        if name and name not in names:
            names.append(name)
    natural_person = any(flag in (True, "true") for flag in _all(notice.get("winner-person")))
    contractors = [] if natural_person else [name for name in names if is_organisation(name)]

    renewals = 0
    for item in _all(notice.get("renewal-maximum-lot")):
        try:
            renewals = max(renewals, int(float(item)))
        except (TypeError, ValueError, OverflowError):
            continue

    value = notice.get("total-value")
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 1000:
        value = None   # notices sometimes carry 0, 0.01, 1 or -1 as a filler
    places = [code for code in dict.fromkeys(_text(c).upper() for c in _all(notice.get("place-of-performance")))
              if code and code not in COUNTRY_CODES]

    return {
        "publication_number": number,
        "publication_date": published,
        "url": NOTICE_URL % (language, number) if _PUBLICATION_NUMBER.fullmatch(number) else None,
        "buyer": _text(_first(notice.get("buyer-name"))),
        "buyer_country": _text(_first(notice.get("buyer-country"))),
        "buyer_city": re.sub(r"(?i)\s*,?\s*cedex.*$", "", _text(_first(notice.get("buyer-city")))).strip(),
        "subject": _text(_first(title)),
        "subject_language": _lang(title),
        "contract_type": _text(_first(notice.get("contract-nature"))),
        "cpv": _text(_first(notice.get("main-classification-proc")) or _first(notice.get("classification-cpv")))[:8],
        "place_of_performance": places,
        "contractors": contractors,
        "contractors_not_named": len(names) - len(contractors),
        "value": float(value) if value is not None else None,
        "currency": (_text(_first(notice.get("total-value-cur"))) or None) if value is not None else None,
        "start": start,
        "start_is_estimate": not starts,
        "end": ends[0] if ends else None,
        "end_dates": ends,
        "end_is_estimate": estimate,
        "renewals": renewals,
        "framework_agreement": any(x and x != "none" for x in _all(notice.get("framework-agreement-lot"))),
        "lots": len(_all(notice.get("identifier-lot"))),
    }


# ---------- which contracts end soon ----------
def add_months(day: datetime.date, months: int) -> datetime.date:
    """The same day of the month, that many months later (31 January + 1 month = the last day of February)."""
    index = day.month - 1 + months
    year, month = day.year + index // 12, index % 12 + 1
    for last in (day.day, 30, 29, 28):
        try:
            return datetime.date(year, month, last)
        except ValueError:
            continue
    raise ValueError("no such date")


def _shorten(title: str, limit: int = 150) -> str:
    """Subjects can run to several lines: cut at a word, with an ellipsis."""
    title = title.strip()
    if len(title) <= limit:
        return title
    return title[:limit].rsplit(" ", 1)[0].rstrip(" ,;:-(") + "…"


def _order(publication_number: str) -> Tuple[int, int]:
    """'796747-2025' -> (2025, 796747): later notices sort higher."""
    try:
        number, year = publication_number.split("-")
        return int(year), int(number)
    except ValueError:
        return 0, 0


def ending_soon(contracts: Iterable[Dict[str, Any]], months: int = 12, today: Optional[datetime.date] = None,
                services_and_supplies_only: bool = False, include_short: bool = False) -> List[Dict[str, Any]]:
    """Of the parsed notices, the contracts that are running and end within the next months, soonest first.

    - A contract counts as running if at least one of its lots ends today or later. Its end is the next of
      these dates.
    - A contract that runs for less than 180 days and is not a framework agreement is left out: a one-off job
      is rarely tendered again. include_short=True keeps it.
    - The same contract often appears in several notices (one per lot, or a corrected notice). Notices with the
      same buyer, subject and end date become one line: the latest notice, with the contractors of all of them.
    """
    if months < 1:
        raise ValueError("months must be at least 1.")
    today = today or datetime.date.today()
    first_day, last_day = today.isoformat(), add_months(today, months).isoformat()
    day = datetime.date.fromisoformat
    seen: Dict[Tuple[str, str, str], Dict[str, Any]] = {}
    for contract in contracts:
        ends = contract.get("end_dates") or []
        coming = [e for e in ends if e >= first_day]
        if not coming:   # no end date known, or every lot has ended
            continue
        if services_and_supplies_only and contract.get("contract_type") not in ("services", "supplies"):
            continue
        start = contract.get("start")
        if (not include_short and start and not contract.get("framework_agreement")
                and (day(ends[-1]) - day(start)).days < MIN_DAYS):
            continue
        row = dict(contract)
        row["contractors"] = list(contract.get("contractors") or [])
        row["end"] = coming[0]   # lots can end on different dates: show the next one
        row["days_left"] = (day(row["end"]) - today).days
        subject = _shorten(row.get("subject", "")[:220])
        key = (row.get("buyer", "")[:140], subject or row.get("publication_number", ""), row["end"])
        old = seen.get(key)
        if old is None:
            seen[key] = row
            continue
        newer, other = (row, old) if _order(row["publication_number"]) > _order(old["publication_number"]) else (old, row)
        newer["contractors"] += [name for name in other["contractors"] if name not in newer["contractors"]]
        newer["contractors_not_named"] = max(newer["contractors_not_named"], other["contractors_not_named"])
        if newer.get("value") is None and other.get("value") is not None:
            newer["value"], newer["currency"] = other["value"], other.get("currency")
        seen[key] = newer
    rows = [{column: row.get(column) for column in COLUMNS} for row in seen.values() if row["end"] <= last_day]
    rows.sort(key=lambda row: (row["end"], _order(row["publication_number"])))
    return rows


@dataclass
class Result:
    """What find_contracts() returns: the contracts, and how much of TED was read to find them."""
    contracts: List[Dict[str, Any]]
    query: str                 # the TED expert-search query that was sent
    today: str                 # the day the list was made
    until: str                 # contracts ending up to this day are included
    notices_matching: int      # award notices that match the query
    notices_read: int          # how many of them were read (the newest ones)
    notices_with_end: int      # how many of those state an end date or a duration
    complete: bool             # False if the page limit stopped the run before all notices were read
    oldest_read: Optional[str] = None   # publication date of the oldest notice read
    source: str = SOURCE


def find_contracts(country: str, region: Union[None, str, Iterable[str]] = None,
                   cpv: Union[None, str, Iterable[str]] = None, months: int = 12,
                   services_and_supplies_only: bool = False, include_short: bool = False,
                   since: Union[str, datetime.date] = DEFAULT_SINCE, max_pages: int = DEFAULT_MAX_PAGES,
                   today: Optional[datetime.date] = None, client: Optional[TedClient] = None) -> Result:
    """Public contracts of one country that end within the next months, soonest first.

    country: three-letter code, as TED writes it (DEU, FRA, LUX ...). A contract belongs to a country when it
        is performed there or, if its notice names no place of performance, when the buyer is based there.
        "buyer_country" of each contract says where the buyer is.
    region: NUTS code of the region where the contract is performed (DEC = Saarland), or several.
    cpv: CPV code prefixes of what is bought ("72" = IT services), as a list or a comma-separated string.
    months: how far ahead to look.
    since: read award notices published from this day on.
    max_pages: stop after this many requests of 250 notices. If that is not enough to read every notice,
        Result.complete is False and the list covers the newest notices only.

    Raises ValueError for a value that cannot be right and TedError if TED cannot be read.
    """
    if int(months) < 1:
        raise ValueError("months must be at least 1.")
    query = build_query(country, region, cpv, since)
    today = today or datetime.date.today()
    notices, total, complete = (client or TedClient()).fetch(query, max_pages)
    parsed = [parse_notice(notice) for notice in notices]
    return Result(
        contracts=ending_soon(parsed, int(months), today, services_and_supplies_only, include_short),
        query=query, today=today.isoformat(), until=add_months(today, int(months)).isoformat(),
        notices_matching=total, notices_read=len(parsed),
        notices_with_end=sum(1 for p in parsed if p["end_dates"]), complete=complete,
        oldest_read=min((p["publication_date"] for p in parsed if p["publication_date"]), default=None))

