"""The trusted guide pages in the library.

Only public-domain text: NIAMS pages, and MedlinePlus topic summaries (never its
A.D.A.M. encyclopedia or drug pages, which are copyrighted).
"""

from dataclasses import dataclass
from typing import Literal

Site = Literal["niams", "medlineplus"]

# How each site is named as a source, exactly as its terms ask to be credited
SOURCE_NAMES: dict[Site, str] = {
    "niams": "NIAMS",
    "medlineplus": "MedlinePlus, National Library of Medicine",
}


@dataclass(frozen=True)
class GuidePage:
    url: str
    site: Site
    # Who it's for, using the "about you" values ("ra", "oa"). Empty means everyone
    conditions: tuple[str, ...]


GUIDE_PAGES: tuple[GuidePage, ...] = (
    GuidePage("https://www.niams.nih.gov/health-topics/arthritis", "niams", ()),
    GuidePage("https://www.niams.nih.gov/health-topics/rheumatoid-arthritis", "niams", ("ra",)),
    GuidePage(
        "https://www.niams.nih.gov/health-topics/rheumatoid-arthritis/diagnosis-treatment-and-steps-to-take",
        "niams",
        ("ra",),
    ),
    GuidePage("https://www.niams.nih.gov/health-topics/osteoarthritis", "niams", ("oa",)),
    GuidePage(
        "https://www.niams.nih.gov/health-topics/osteoarthritis/diagnosis-treatment-and-steps-to-take",
        "niams",
        ("oa",),
    ),
    GuidePage("https://medlineplus.gov/arthritis.html", "medlineplus", ()),
    GuidePage("https://medlineplus.gov/rheumatoidarthritis.html", "medlineplus", ("ra",)),
    GuidePage("https://medlineplus.gov/osteoarthritis.html", "medlineplus", ("oa",)),
    GuidePage("https://medlineplus.gov/assistivedevices.html", "medlineplus", ()),
    GuidePage("https://medlineplus.gov/chronicpain.html", "medlineplus", ()),
)
