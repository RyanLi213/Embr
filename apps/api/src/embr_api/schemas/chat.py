"""Shapes of what Ask Embr's chat takes in and streams back, with their rules.

The website sends the conversation so far (Embr doesn't save it), and the answer
streams back as a series of events, each with a `type`. The order is always:
`remaining` first, then a `fixed` reply, an `error`, or the answer (`text` pieces,
then `sources`), maybe a `suggestion`, and `done` last.
"""

from typing import Annotated, Literal, Self

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

from embr_api.schemas.about_you import Condition, Joint, Topic

# Each message is at most this long, and a conversation at most this many turns (spec)
MAX_MESSAGE_CHARACTERS = 1000
MAX_TURNS = 10


def _not_blank(text: str) -> str:
    if not text.strip():
        raise ValueError("a message can't be only spaces")
    return text


class ChatTurn(BaseModel):
    """One message in the conversation: from the person (`user`) or from Ask Embr."""

    model_config = ConfigDict(extra="forbid", strict=True)

    role: Literal["user", "assistant"]
    content: Annotated[
        str, Field(min_length=1, max_length=MAX_MESSAGE_CHARACTERS), AfterValidator(_not_blank)
    ]


class ChatRequest(BaseModel):
    """The conversation so far, ending with the person's new question."""

    model_config = ConfigDict(extra="forbid", strict=True)

    messages: Annotated[list[ChatTurn], Field(min_length=1, max_length=MAX_TURNS)]

    @model_validator(mode="after")
    def _starts_and_ends_with_the_person(self) -> Self:
        if self.messages[0].role != "user" or self.messages[-1].role != "user":
            raise ValueError("the conversation must start and end with the person")
        return self


class ChatRemaining(BaseModel):
    """Always first: how many more questions the person can ask in the next 24 hours."""

    type: Literal["remaining"] = "remaining"
    left: int


FixedReason = Literal["limit", "medical", "emergency", "crisis", "off_topic", "not_in_guides"]


class ChatFixed(BaseModel):
    """A fixed, pre-written reply instead of an answer. The website shows the words for
    each reason, so the API never sends health-safety wording of its own."""

    type: Literal["fixed"] = "fixed"
    reason: FixedReason
    # Only with `limit`: about how many hours until they can ask again
    retry_in_hours: int | None = None


class ChatText(BaseModel):
    """The next piece of the answer, as it's written."""

    type: Literal["text"] = "text"
    text: str


class ChatSource(BaseModel):
    """A page the answer came from."""

    title: str
    # Who published it, for example "NIAMS"
    source: str
    url: str


class ChatSources(BaseModel):
    """After the answer: the pages it actually used, each once, in the order first used."""

    type: Literal["sources"] = "sources"
    sources: list[ChatSource]


class ChatSuggestion(BaseModel):
    """Something new the person said about themselves, that Ask Embr could remember.
    Never saved by the API: the person confirms it, then the website saves it."""

    type: Literal["suggestion"] = "suggestion"
    # A different kind of arthritis than the one saved, or None if it's the same
    condition: Condition | None
    # Joints and topics they mentioned that aren't saved yet
    joints: list[Joint]
    topics: list[Topic]


class ChatError(BaseModel):
    """The AI couldn't answer (it's down, timed out, or refused)."""

    type: Literal["error"] = "error"
    code: Literal["ai_unavailable"]


class ChatDone(BaseModel):
    """Always last."""

    type: Literal["done"] = "done"


ChatEvent = Annotated[
    ChatRemaining | ChatFixed | ChatText | ChatSources | ChatSuggestion | ChatError | ChatDone,
    Field(discriminator="type"),
]
