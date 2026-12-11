"""India event taxonomy v2 (N2b): one or more event types per document.

Exchange filings come pre-labelled, and that label is used first: the feed itself (NSE's
results, board meetings and insider-trading feeds), else the exchange's category for the
filing, mapped by the table below. Headlines and summaries without a usable category (BSE,
NSE's "General Updates", publisher news) fall back to keyword rules, which are weaker.

Labels and their meaning: docs/event-taxonomy.md. Revision 1 is rules only; the design's
next step is a small classifier trained on filing-labelled headlines.
"""

import re
from datetime import UTC, datetime
from typing import Any, cast

from aegis.domain.models import AnalysisResult, IndiaEventLabel, IndiaEventResult, NewsDocument
from aegis.intelligence.common import envelope, validate_document
from aegis.intelligence.config import ModelSpec

FEED_CONFIDENCE, CATEGORY_CONFIDENCE, KEYWORD_CONFIDENCE = 0.95, 0.9, 0.6

# Feeds that are one event type by construction.
FEEDS: dict[str, IndiaEventLabel] = {
    "nse-financial-results": "results",
    "nse-board-meetings": "board_meeting",
    "nse-insider-trading": "insider_trade",
}

# Exchange categories (NSE's announcement subjects; NSE's corporate-action PURPOSE text),
# matched as lower-case substrings, first match wins (so the order matters). None means
# "generic": fall back to keyword rules on the headline.
CATEGORIES: tuple[tuple[tuple[str, ...], IndiaEventLabel | None], ...] = (
    (("financial result", "integrated filing- financial"), "results"),
    (("board meeting",), "board_meeting"),
    (("credit rating",), "rating_change"),
    (("bagging", "receiving of order", "orders/contracts"), "order_win"),
    (
        ("acquisition", "amalgamation", "merger", "scheme of arrangement", "demerger"),
        "acquisition_merger",
    ),
    (
        (
            "change in director",
            "change in management",
            "resignation",
            "appointment",
            "cessation",
            "change in key managerial",
            "change in auditor",
        ),
        "management_change",
    ),
    (
        (
            "qualified institutional",
            "preferential",
            "rights issue",
            "fund raising",
            "allotment of securities",
            "allotment of equity",
            "issue of securities",
        ),
        "fund_raise",
    ),
    (("dividend",), "dividend"),
    (("buyback", "buy back", "buy-back"), "buyback"),
    (("bonus", "split", "sub-division", "consolidation of shares"), "bonus_split"),
    (("pledge", "encumbrance"), "pledge"),
    (
        ("insider trading", "reg. 7", "regulation 7", "sast", "takeover regulations"),
        "insider_trade",
    ),
    (("actions initiated", "orders passed", "action(s) taken", "penalt"), "regulatory_action"),
    (("litigation", "dispute"), "litigation"),
    (
        (
            "analyst",
            "investor meet",
            "con. call",
            "trading window",
            "security cover",
            "newspaper",
            "redemption",
            "payment of interest",
            "certificate",
            "shareholders meeting",
            "annual general meeting",
            "postal ballot",
            "record date",
            "loss of share",
            "duplicate share",
            "esop",
            "esos",
            "compliance",
        ),
        "routine",
    ),
    # Generic subjects last, so "Financial Result Updates" is results and "Record Date
    # Updates" routine before "updates" makes a category generic.
    (("general update", "updates", "press release", "announcement", "clarification"), None),
)


def _words(*patterns: str) -> re.Pattern[str]:
    return re.compile(r"(?<![\w-])(?:" + "|".join(patterns) + r")(?![\w-])", re.IGNORECASE)


# Keyword rules over the headline and summary. Every rule that matches adds its label;
# "routine" is kept only when no other rule matched.
KEYWORDS: tuple[tuple[IndiaEventLabel, re.Pattern[str]], ...] = (
    (
        "results",
        _words(
            r"financial results?",
            r"quarterly results?",
            r"q[1-4] results?",
            r"q[1-4]fy\d\d",
            r"net profit",
            r"earnings",
            r"results for the",
        ),
    ),
    ("guidance", _words(r"guidance", r"outlook", r"targets? .{0,20}growth")),
    (
        "acquisition_merger",
        _words(
            r"acquisitions?",
            r"acquires?",
            r"acquired",
            r"mergers?",
            r"amalgamation",
            r"takeover",
            r"demerger",
            r"scheme of arrangement",
        ),
    ),
    (
        "fund_raise",
        _words(
            r"qip",
            r"qualified institutional placement",
            r"rights issue",
            r"preferential (?:issue|allotment)",
            r"fund ?raising",
            r"rais(?:es|ed|e|ing) (?:₹|rs\.?|inr|\$|usd) ?[\d,.]+",
            r"anchor (?:investors|round|book)",
            r"ncds?",
        ),
    ),
    ("dividend", _words(r"dividends?")),
    ("buyback", _words(r"buy-?backs?")),
    (
        "bonus_split",
        _words(r"bonus issue", r"bonus shares?", r"stock split", r"split", r"sub-?division"),
    ),
    (
        "rating_change",
        _words(
            r"credit rating", r"ratings?", r"upgrades?", r"upgraded", r"downgrades?", r"downgraded"
        ),
    ),
    (
        "management_change",
        _words(
            r"appoints?",
            r"appointed",
            r"appointment",
            r"resigns?",
            r"resigned",
            r"resignation",
            r"cessation",
            r"steps down",
            r"new (?:ceo|cfo|md|chairman)",
        ),
    ),
    ("pledge", _words(r"pledged?", r"pledges", r"encumbrance", r"invocation")),
    ("insider_trade", _words(r"insider trading", r"promoters? (?:buys?|sells?|bought|sold)")),
    ("bulk_block_deal", _words(r"bulk deals?", r"block deals?")),
    (
        "regulatory_action",
        _words(
            r"sebi (?:order|orders|penalty|notice|probe|bars?)",
            r"penalty",
            r"show[- ]cause",
            r"fined",
            r"probe",
            r"orders passed",
            r"actions? (?:initiated|taken)",
        ),
    ),
    (
        "litigation",
        _words(
            r"litigation",
            r"lawsuit",
            r"court",
            r"tribunal",
            r"nclt",
            r"nclat",
            r"arbitration",
            r"plea",
            r"sat",
        ),
    ),
    (
        "plant_disruption",
        _words(
            r"fire",
            r"explosion",
            r"accident",
            r"shutdown",
            r"shut down",
            r"plant closure",
            r"strike",
            r"lockout",
        ),
    ),
    (
        "sector_policy",
        _words(
            r"gst council",
            r"cabinet approves?",
            r"ministry",
            r"pli scheme",
            r"import duty",
            r"export duty",
            r"tariffs?",
        ),
    ),
    ("board_meeting", _words(r"board meeting")),
    (
        "routine",
        _words(
            r"trading window",
            r"investor meet",
            r"analyst meet",
            r"con\.? call",
            r"newspaper publication",
            r"security cover",
            r"payment of interest",
            r"redemption",
            r"intimation",
        ),
    ),
)
# An order or contract counts as won only with a verb of winning.
ORDER = _words(r"orders?", r"contracts?", r"letter of award", r"project")
WON = _words(
    r"wins?",
    r"won",
    r"bags?",
    r"bagged",
    r"receives?",
    r"received",
    r"receipt",
    r"secures?",
    r"secured",
    r"awarded",
    r"lowest bidder",
    r"inks?",
)


def category_label(category: str) -> tuple[bool, IndiaEventLabel | None]:
    """(matched, label): matched with None means a generic category."""
    text = category.casefold()
    for needles, label in CATEGORIES:
        if any(needle in text for needle in needles):
            return True, label
    return False, None


def keyword_labels(text: str) -> list[IndiaEventLabel]:
    labels = [label for label, pattern in KEYWORDS if pattern.search(text)]
    if ORDER.search(text) and WON.search(text):
        labels.insert(0, "order_win")
    labels = list(dict.fromkeys(labels))
    if len(labels) > 1 and "routine" in labels:
        labels.remove("routine")
    return labels


def classify(
    title: str, text: str, filing: dict[str, Any] | None
) -> list[tuple[IndiaEventLabel, float, str, str | None]]:
    """(label, confidence, rule, category) for one document; at least one row."""
    category = str(filing.get("category") or "") if filing else ""
    if filing and filing.get("feed") in FEEDS:
        return [(FEEDS[str(filing["feed"])], FEED_CONFIDENCE, "exchange_feed", category or None)]
    if filing and category:
        matched, label = category_label(category)
        if label is not None:
            return [(label, CATEGORY_CONFIDENCE, "exchange_category", category)]
        if not matched and filing.get("feed") == "nse-corporate-actions":
            # A PURPOSE text no table entry knows: read it as a headline.
            title = f"{category} {title}"
    found = keyword_labels(f"{title}\n{text}")
    rows = [(label, KEYWORD_CONFIDENCE, "keywords", category or None) for label in found]
    return rows or [("other", KEYWORD_CONFIDENCE, "keywords", category or None)]


class IndiaEventClassifier:
    def __init__(self) -> None:
        self.spec = ModelSpec(backend="baseline", model_name="india-events", revision="1")

    def classify(self, document: NewsDocument, filing: dict[str, Any] | None) -> AnalysisResult:
        validate_document(document)
        started = datetime.now(UTC)
        outputs = tuple(
            IndiaEventResult(
                label=label,
                confidence=confidence,
                rule=cast(Any, rule),
                category=category[:512] if category else None,
            )
            for label, confidence, rule, category in classify(document.title, document.text, filing)
        )
        return envelope(
            document,
            self.spec,
            outputs,
            started,
            {"india_events": "1"},
            context={
                "filing": filing,
                "feeds": FEEDS,
                "categories": [[list(needles), label] for needles, label in CATEGORIES],
                "keywords": [[label, pattern.pattern] for label, pattern in KEYWORDS],
            },
        )
