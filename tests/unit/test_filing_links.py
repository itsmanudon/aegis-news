"""Who a filing may alert on (N2a, linker revision 2): its filer, and nobody else.

StockViz alerts holders from relevance 75. The names are real companies on NSE or BSE with
their stored aliases; the headlines are made up in the exchanges' style. An unlisted filer
often shares its first word with a listed company, and a filing often names the listed
company that rated it, lent to it, or keeps its register.
"""

from datetime import UTC, datetime

import pytest

from aegis.domain.models import Entity
from aegis.intelligence.errors import NoPredictions
from aegis.intelligence.linking import BodyMention, EntityLinker, Subject, headline_entities
from aegis.intelligence.resolution import Resolver, match_keys
from tests.unit.test_entity_linking import doc

ALERT = 75
NOW = datetime(2026, 12, 29, tzinfo=UTC)
LISTED = {
    # name: aliases, as the company list and data/instruments/india_aliases.json give them
    "Reliance Industries Limited": ("RIL", "Reliance"),
    "Mahindra & Mahindra Limited": ("M&M", "Mahindra"),
    "Kotak Mahindra Bank Limited": ("Kotak Bank", "Kotak Mahindra"),
    "Larsen & Toubro Limited": ("L&T", "Larsen"),
    "Tata Steel Limited": (),
    "Tata Consultancy Services Limited": ("TCS", "Tata Consultancy"),
    "Bajaj Finance Limited": (),
    "HDFC Bank Limited": (),
    "State Bank of India": ("SBI", "State Bank"),
    "Axis Bank Limited": (),
    "IDBI Bank Limited": ("IDBI",),
    "CRISIL Limited": (),
    "ICRA Limited": (),
    "CARE Ratings Limited": (),
    "KFin Technologies Limited": ("KFintech",),
    "Computer Age Management Services Limited": ("CAMS",),
    "BSE Limited": (),
    "Info Edge (India) Limited": ("Info Edge", "Naukri"),
}
IDS = {name: f"ent_00000000-0000-4000-8000-{n:012d}" for n, name in enumerate(LISTED)}
ENTITIES = tuple(
    Entity(entity_id=IDS[name], canonical_name=name, kind="organization", created_at=NOW)
    for name in LISTED
)
NAMES = {
    IDS[name]: tuple(dict.fromkeys(k for value in (name, *aliases) for k in match_keys(value)))
    for name, aliases in LISTED.items()
}

# (headline, the listed companies it names without being about them)
AWKWARD = [
    # Unlisted companies that share a listed company's first words.
    ("Reliance Commercial Finance Limited: Credit rating downgrade", {"Reliance Industries"}),
    ("Reliance Home Finance Limited: Default on debentures", {"Reliance Industries"}),
    ("Mahindra Rural Housing Finance Limited: Interest payment", {"Mahindra & Mahindra"}),
    ("Kotak Mahindra Prime Limited: Record date for NCDs", {"Kotak Mahindra Bank"}),
    ("Larsen Projects Finance Limited: Resignation of director", {"Larsen & Toubro"}),
    ("Tata Steel Downstream Products Limited: Updates", {"Tata Steel"}),
    ("SBI Global Factors Limited: Commercial paper redemption", {"State Bank of India"}),
    # Rating agencies.
    ("Arka Fincap Limited: Rating downgraded to D by CRISIL", {"CRISIL"}),
    ("Navi Finserv Limited: ICRA and CARE Ratings revise outlook", {"ICRA", "CARE Ratings"}),
    # Registrars, auditors.
    ("DMI Finance Limited: KFin Technologies appointed as Registrar", {"KFin Technologies"}),
    ("IFL Finance Limited: Change of registrar from CAMS to KFintech", {"KFin", "Computer Age"}),
    ("Arka Fincap Limited: Deloitte Haskins and Sells resign as auditors", set()),
    # Banks as lenders and trustees.
    ("Gammon Infra Limited: Loan default to State Bank of India", {"State Bank of India"}),
    ("Navi Finserv Limited: Consortium of HDFC Bank, Axis Bank and SBI", {"HDFC", "Axis", "State"}),
    ("DMI Finance Limited: IDBI Trusteeship Services calls an event of default", {"IDBI Bank"}),
    # Exchanges.
    ("Arka Fincap Limited: Reply to BSE Limited on price movement", {"BSE"}),
    ("Navi Finserv Limited: Fine levied by BSE", {"BSE"}),
]


def named(title: str, *, filing: bool) -> tuple[list[tuple[str, int]], frozenset[str]]:
    # A filing is read without the loose matcher, which takes "Infra" for ICRA.
    return headline_entities(title, ENTITIES, NAMES, Resolver(), exact=filing)


def relevances(title: str, subject: Subject | None, *, filing: bool, body=()) -> dict[str, int]:
    try:
        headline, namesakes = named(title, filing=filing)
        result = EntityLinker().link(
            doc(title), subject, headline, list(body), {}, filing=filing, namesakes=namesakes
        )
    except NoPredictions:
        return {}
    return {row.entity_id: row.relevance for row in result.outputs}


def ids(starts: set[str]) -> set[str]:
    return {IDS[name] for name in LISTED if any(name.startswith(start) for start in starts)}


@pytest.mark.parametrize(("title", "others"), AWKWARD, ids=[title for title, _ in AWKWARD])
def test_an_unknown_filer_alerts_nobody(title, others):
    found = relevances(title, None, filing=True)
    # The headline scan does find them: what matters is what they score.
    assert set(found) == ids(others)
    assert set(found.values()) <= {70}


@pytest.mark.parametrize(("title", "others"), AWKWARD, ids=[title for title, _ in AWKWARD])
def test_a_known_filer_is_the_only_one_to_alert(title, others):
    filer = IDS["Info Edge (India) Limited"]
    found = relevances(title, Subject(filer, "scrip_code"), filing=True)
    assert {entity for entity, score in found.items() if score >= ALERT} == {filer}
    assert found == {filer: 100, **dict.fromkeys(ids(others), 70)}


@pytest.mark.parametrize("company", ["CRISIL Limited", "BSE Limited", "HDFC Bank Limited"])
def test_the_same_companies_alert_on_their_own_filings(company):
    filer = IDS[company]
    title = f"{company}: Appointment of director"
    assert relevances(title, Subject(filer, "company_name"), filing=True) == {filer: 100}


def test_a_name_repeated_in_the_filings_text_still_does_not_alert():
    crisil = IDS["CRISIL Limited"]
    title = "Sector update: rating action"
    body = [BodyMention(crisil, n * 20) for n in range(12)]
    assert relevances(title, None, filing=True, body=body) == {crisil: 70}


def test_a_news_headline_scores_as_before():
    crisil, tcs = IDS["CRISIL Limited"], IDS["Tata Consultancy Services Limited"]
    assert relevances("CRISIL profit jumps 20%", None, filing=False) == {crisil: 100}
    title = "TCS outlook raised by CRISIL"
    assert relevances(title, None, filing=False) == {tcs: 90, crisil: 80}


RIL, M_AND_M = IDS["Reliance Industries Limited"], IDS["Mahindra & Mahindra Limited"]
SBI = IDS["State Bank of India"]
TATA_STEEL = IDS["Tata Steel Limited"]


@pytest.mark.parametrize(
    ("title", "named_company"),
    [
        ("Reliance Commercial Finance downgraded to D", RIL),
        ("Reliance Home Finance defaults on debentures", RIL),
        ("Reliance Power shares jump 10%", RIL),
        ("RELIANCE POWER SHARES JUMP", RIL),
        ("Lenders take Reliance Capital to court", RIL),
        ("Reliance Infrastructure wins arbitration", RIL),
        ("Reliance General Insurance gets a new owner", RIL),
        ("Mahindra Rural Housing Finance raises Rs 500 crore", M_AND_M),
        ("Larsen Projects Finance names a new director", IDS["Larsen & Toubro Limited"]),
        ("State Bank of Pakistan holds rates", SBI),
    ],
)
def test_news_of_a_company_that_shares_a_short_name_does_not_alert(title, named_company):
    assert relevances(title, None, filing=False) == {named_company: 70}


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("Reliance shares rise 3%", {RIL: 100}),
        ("Reliance Shares Rise 3%", {RIL: 100}),
        ("Reliance Q3 Results: Profit Up 9%", {RIL: 100}),
        ("Reliance Industries to invest in green energy", {RIL: 100}),
        ("Reliance to buy power assets", {RIL: 100}),
        ("RIL profit beats estimates", {RIL: 100}),
        ("Reliance Jio adds 4 million users", {RIL: 100}),
        ("Mahindra unveils new SUV", {M_AND_M: 100}),
        ("State Bank of India raises deposit rates", {SBI: 100}),
        ("State Bank raises deposit rates", {SBI: 100}),
        ("Tata Steel cuts jobs in Port Talbot", {TATA_STEEL: 100}),
        ("Bajaj Finance Q3 profit rises", {IDS["Bajaj Finance Limited"]: 100}),
        ("TCS wins deal from State Bank", {IDS["Tata Consultancy Services Limited"]: 90, SBI: 80}),
        # The company's own name elsewhere in the headline counts in full.
        ("Reliance Power signs coal deal with Reliance Industries", {RIL: 100}),
        ("Reliance Capital sale: RIL stays out", {RIL: 100}),
        # Only the companies the story is about are ranked.
        ("Reliance Capital sued by HDFC Bank", {RIL: 70, IDS["HDFC Bank Limited"]: 100}),
    ],
)
def test_ordinary_news_headlines_keep_their_scores(title, expected):
    assert relevances(title, None, filing=False) == expected


def test_tata_motors_keeps_its_headlines():
    """Listed as Tata Motors Passenger Vehicles, so "Tata Motors" is a short name too."""
    entity = Entity(
        entity_id=RIL,
        canonical_name="Tata Motors Passenger Vehicles Limited",
        kind="organization",
        created_at=NOW,
    )
    names = {RIL: ("tata motors passenger vehicles", "tata motors")}

    def weak(title):
        found, namesakes = headline_entities(title, (entity,), names, Resolver())
        assert [entity_id for entity_id, _ in found] == [RIL]
        return bool(namesakes)

    assert not weak("Tata Motors cuts prices") and not weak("Tata Motors Cuts Prices")
    assert weak("Tata Motors Finance raises funds")
