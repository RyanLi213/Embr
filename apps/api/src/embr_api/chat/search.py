"""Which pages fit a person, and when the library is too far from a question to answer it."""

from embr_api.repositories.library import ChunkHit
from embr_api.schemas.about_you import Condition

# The furthest the closest piece may be (cosine distance) for Ask Embr to answer. Past it,
# the fixed "not in my guides" reply. On the 159 retrieval questions (PR 1's fixture), all
# but one find a piece closer than this. The answer benchmark retunes it
NOT_IN_GUIDES_DISTANCE = 0.72

# The library tags pages with "ra" and "oa"; "both" fits either
_TAGS: dict[Condition, tuple[str, ...]] = {"ra": ("ra",), "oa": ("oa",), "both": ("ra", "oa")}


def preferred_conditions(condition: Condition | None) -> tuple[str, ...]:
    """The library's condition tags that fit the person's answer. None for "another kind"
    or "not sure": no page is preferred."""
    return _TAGS.get(condition, ()) if condition else ()


def close_enough(hits: list[ChunkHit]) -> bool:
    """Whether the closest piece is near enough to the question to answer from."""
    return bool(hits) and hits[0].distance <= NOT_IN_GUIDES_DISTANCE
