from typing import Annotated, Literal
from pydantic import BaseModel, Field, StringConstraints

ToneOption = Literal["Professional", "Casual", "Storytelling", "Technical", "Founder"]
LengthOption = Literal["Short", "Medium", "Long"]
EmojiLevelOption = Literal["None", "Low", "Medium", "High"]

BulletsText = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=4000),
]


class PostRequest(BaseModel):
    """Validated input payload for LinkedIn post generation."""

    bullets: BulletsText
    tone: ToneOption
    length: LengthOption
    emojiLevel: EmojiLevelOption


class PostResponse(BaseModel):
    """Structured response payload containing the generated LinkedIn post."""

    post: str = Field(..., min_length=1)
