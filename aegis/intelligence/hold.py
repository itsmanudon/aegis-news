"""Publishers held back from publication until the owner confirms their terms.

Their headlines are collected and analysed locally, but the downstream feed
(``/feed/documents``) leaves them out. The public showcase publishes only the sources on
its own allow-list (``aegis.showcase.sources.REGISTRY``), so they cannot reach it either.

To publish one, the owner confirms its RSS terms (board item O7) and removes it here.
"""

from typing import Any

from sqlalchemy import and_, or_

from aegis.persistence.models import IngestionRow, SourceRow

# Publisher home pages, as data/feeds/india.json gives them, and the hosts their
# article links use. Moneycontrol and Mint are off in the feed file; they are listed so
# that turning them on does not publish them.
HELD_PUBLISHERS: dict[str, str] = {
    "https://economictimes.indiatimes.com/": "economictimes.indiatimes.com",
    "https://www.business-standard.com/": "www.business-standard.com",
    "https://www.thehindubusinessline.com/": "www.thehindubusinessline.com",
    "https://www.moneycontrol.com/": "www.moneycontrol.com",
    "https://www.livemint.com/": "www.livemint.com",
}


def published() -> Any:
    """SQL condition: the document's publisher and its link are both free to publish.

    The query must join ``SourceRow`` and ``IngestionRow``.
    """
    publisher_free = or_(SourceRow.url.is_(None), SourceRow.url.not_in(list(HELD_PUBLISHERS)))
    link_free = or_(
        IngestionRow.source_url.is_(None),
        and_(
            *(
                IngestionRow.source_url.not_like(f"%://{host}/%")
                for host in HELD_PUBLISHERS.values()
            )
        ),
    )
    return and_(publisher_free, link_free)
