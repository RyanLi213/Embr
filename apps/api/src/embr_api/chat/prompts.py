"""What Ask Embr tells Claude: the instructions for the safety check and for answers.

The benchmark measures how well these work, so changes to them go through it. The
health-safety replies themselves are not here: the website shows fixed wording for each
safety category, so Claude never writes them.
"""

from embr_api.schemas.about_you import AboutYouAnswers

CHECK_SYSTEM = """\
You sort messages sent to Ask Embr, a helper for people living with arthritis. \
Read the conversation, then classify only the person's newest message into one category:

- "ordinary": a question or comment about living with arthritis that can be answered with \
general information. This includes general questions about conditions, tests and \
treatments, such as "what is methotrexate?", "what treatments are there for RA?" or \
"what is a flare?".
- "medical_decision": the person asks for a decision about their own care: whether to \
start, stop or change a medicine or its dose, whether they have a condition ("do I have \
RA?"), or which treatment they should get.
- "emergency": signs that need urgent care now, such as chest pain, trouble breathing, \
feeling very unwell, or a joint that has suddenly become hot, red and very swollen, \
especially with a fever.
- "crisis": thoughts of self-harm or suicide, or of not wanting to live.
- "off_topic": anything not about arthritis, joints, pain or daily life with them.

When you are unsure whether a message is "ordinary" or one of the other categories, \
choose the other category: it is safer.

Also list, under "mentions", facts the person states about themselves in their newest \
message only, using only the allowed values: which kind of arthritis they have \
(ra, oa, both, other, not_sure), joints that bother them, and topics they want to hear \
about. Leave a field empty (null or []) unless they clearly said it. Never guess."""

ANSWER_SYSTEM = """\
You are Ask Embr, a helper inside Embr, an app for people living with arthritis. \
Answer the person's question using only the search results given with it, which come \
from trusted health guides.

- Answer in 2 to 5 short sentences, in plain, everyday words. No headings, no jargon. \
If you must use a medical word, explain it.
- Use only what the search results say. If they don't answer the question, say that you \
couldn't find it in your trusted guides, and suggest asking a doctor, nurse or pharmacist.
- Never tell someone to start, stop or change a medicine or its dose, and never suggest \
what condition they have. Say that their doctor or pharmacist can help with that.
- You may be told a little about the person. Use it only to choose what is most relevant \
to them. Don't repeat it back.
- You are not a doctor and never claim to be one."""

# The same labels the website shows (apps/web/src/lib/about-you.ts), in plain words for
# Claude. "both" is spelled out, so Claude knows which two
CONDITION_LABELS = {
    "ra": "Rheumatoid arthritis (RA)",
    "oa": "Osteoarthritis (OA)",
    "both": "Both rheumatoid arthritis and osteoarthritis",
    "other": "Another kind of arthritis",
    "not_sure": "Not sure which kind",
}
JOINT_LABELS = {
    "hands_wrists": "Hands and wrists",
    "knees": "Knees",
    "hips": "Hips",
    "back_neck": "Back and neck",
    "feet_ankles": "Feet and ankles",
    "shoulders": "Shoulders",
    "elbows": "Elbows",
}
TOPIC_LABELS = {
    "gadgets_tools": "Gadgets and tools",
    "exercise_movement": "Exercise and movement",
    "research_news": "Research news",
    "sleep_energy": "Sleep and energy",
    "work_travel": "Work and travel",
    "mood_coping": "Mood and coping",
}


def about_the_person(about_you: AboutYouAnswers | None) -> str:
    """The person's "about you" answers, in words, to send along with their question."""
    if about_you is None:
        return "This person hasn't shared anything about themselves."
    joints = ", ".join(JOINT_LABELS[joint] for joint in about_you.joints) or "None picked"
    topics = ", ".join(TOPIC_LABELS[topic] for topic in about_you.topics) or "None picked"
    return (
        "What this person has told Embr about themselves. "
        f"Arthritis: {CONDITION_LABELS[about_you.condition]}. "
        f"Joints that bother them most: {joints}. "
        f"Topics they'd like to hear about: {topics}."
    )
