"""DeepSeek API wrapper (OpenAI-compatible endpoint).

Model ids as of Aug 2026: `deepseek-v4-flash`, `deepseek-v4-pro`, and
`deepseek-v4-flash-vision-exp`. The older `deepseek-chat` / `deepseek-reasoner`
names were retired on 2026-07-24 and will fail.

Every call here is stateless: the message list is rebuilt from scratch each
time and no history is kept anywhere in the process. That is deliberate — it
caps the cost of a call at the size of its own prompt, no matter how many
questions have been asked before it.
"""
from __future__ import annotations

import base64
import io
from dataclasses import dataclass
from functools import lru_cache

from PIL import Image
from openai import OpenAI

from core.config import settings


@dataclass(frozen=True)
class Reply:
    text: str
    prompt_tokens: int = 0
    completion_tokens: int = 0

    @property
    def tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens

    def __str__(self) -> str:
        return self.text


@lru_cache(maxsize=1)
def _client() -> OpenAI:
    return OpenAI(api_key=settings.require_api_key(), base_url=settings.base_url)


def _reply(resp) -> Reply:
    usage = getattr(resp, "usage", None)
    return Reply(
        text=resp.choices[0].message.content or "",
        prompt_tokens=getattr(usage, "prompt_tokens", 0) or 0,
        completion_tokens=getattr(usage, "completion_tokens", 0) or 0,
    )


def _prepare(image: Image.Image) -> str:
    """PIL image -> base64 JPEG data payload, downscaled to a sane edge length.

    A raw 2560-wide screenshot costs several times what a 1600-wide one does in
    image tokens and reads no better for typed text, so the shrink happens here
    rather than being left to each caller to remember.
    """
    img = image.convert("RGB")
    longest = max(img.size)
    if longest > settings.max_image_edge:
        scale = settings.max_image_edge / longest
        img = img.resize(
            (max(1, round(img.width * scale)), max(1, round(img.height * scale))),
            Image.LANCZOS,
        )
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85)
    return base64.b64encode(buf.getvalue()).decode()


def complete(system: str, user: str, model: str | None = None) -> Reply:
    resp = _client().chat.completions.create(
        model=model or settings.llm_model,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    )
    return _reply(resp)


def ask_about_image(image: Image.Image, question: str, model: str | None = None) -> Reply:
    """`image` is a PIL.Image. Sent straight to the vision model — no OCR step,
    no vector store, nothing persisted."""
    b64 = _prepare(image)
    resp = _client().chat.completions.create(
        model=model or settings.vision_model,
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/jpeg;base64,{b64}"},
                    },
                    {"type": "text", "text": question},
                ],
            }
        ],
    )
    return _reply(resp)
