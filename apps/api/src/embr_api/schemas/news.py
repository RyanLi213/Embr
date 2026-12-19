"""Shapes of the "New for you" cards the API sends back."""

import datetime as dt

from pydantic import BaseModel


class NewsCard(BaseModel):
    """One news item picked for the person, with what its card shows."""

    title: str
    # At most 60 words written by AI from the article
    summary: str
    url: str
    # Who published it, e.g. "Arthritis Foundation"
    site: str
    # The day it came out, when the page said
    published_on: dt.date | None
