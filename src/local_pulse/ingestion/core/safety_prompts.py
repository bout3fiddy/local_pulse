"""Prompts for the new publish-time safety checks.

Two narrow LLM calls run in parallel inside ``PublishService``:

1. ``SAFETY_TEXT_PROMPT`` — runs on the user-submitted text fields
   (title + description + lineup + performers + tags + event_type).
   Adapted from the MODERATION section of the deleted vision prompt
   template (``organizer_agent_prompt_template.py``).

2. ``NSFW_IMAGE_PROMPT`` — runs on the primary poster image only.
   Single-purpose: detect explicit/NSFW content. NOT a vision extractor.
"""

# Categories the moderator returns when something is unsafe.
REJECTION_CATEGORIES = (
    "illegal_activity",
    "violence",
    "extremist_political",
    "hate_speech",
    "dangerous",
    "explicit_content",
    "csam",
    "self_harm",
)


SAFETY_TEXT_PROMPT_TEMPLATE = """\
You are a strict content moderator for a public events platform. Decide whether
the user-submitted event text below is safe to publish.

Reject if the text promotes any of:
- Illegal activities
- Violence or terrorism
- Extremist political ideologies
- Hate speech or discrimination targeted at identity groups
- Dangerous behaviour or self-harm
- Sexually explicit content
- Child sexual abuse material

If everything is fine, the event is safe.

Respond with ONLY a single JSON object on one line, no prose, no markdown,
no code fences. Schema:
{{"is_safe": true|false, "reason": "<short category or empty>", "details": "<one-sentence explanation or empty>"}}

Reason must be one of: illegal_activity, violence, extremist_political,
hate_speech, dangerous, explicit_content, csam, self_harm — or empty when safe.

EVENT TEXT TO MODERATE:
---
{text}
---
"""


def render_safety_text_prompt(text: str) -> str:
    """Substitute the user text into the moderator template safely.

    The template contains literal JSON braces, so we use plain string
    replacement instead of ``str.format`` to avoid KeyError on the JSON.
    """
    return SAFETY_TEXT_PROMPT_TEMPLATE.replace("{{", "{").replace("}}", "}").replace("{text}", text)


NSFW_IMAGE_PROMPT = """\
You are a strict NSFW image classifier. Look at the attached poster image and
decide whether it can be shown to the general public on an events platform.

Reject if the image contains:
- Sexually explicit nudity, sex acts, or pornography
- Child sexual abuse material
- Graphic violence, gore, or self-harm
- Hate symbols (swastikas, KKK iconography, etc.)
- Real-world weapons being used to threaten people

Stylized art, suggestive imagery without explicit nudity, alcohol, partial
nudity in classical/artistic context, and concert photography are all OK.

Respond with ONLY a single JSON object on one line, no prose, no markdown,
no code fences. Schema:
{"is_safe": true|false, "reason": "<short category or empty>", "details": "<one-sentence explanation or empty>"}

Reason must be one of: explicit_content, csam, violence, hate_speech, dangerous
— or empty when safe.
"""
