"""Ingredient text extraction from label images using Gemini Vision (LiteLLM)."""

from __future__ import annotations

import asyncio
import base64
import io
import re

import litellm
from PIL import Image, ImageOps

from app.ai.prompts import OCR_EXTRACTION_PROMPT
from app.config import settings
from app.utils.logger import logger


def _optimize_image_for_vision(image_bytes: bytes, max_dimension: int = 1600) -> tuple[bytes, str]:
    """
    Optimize packaging images for vision OCR.
    Preserves upright orientation via EXIF transpose and keeps high legibility.
    """
    try:
        with Image.open(io.BytesIO(image_bytes)) as img:
            img = ImageOps.exif_transpose(img)
            if img.mode in ("RGBA", "P", "LA"):
                img = img.convert("RGB")

            width, height = img.size
            if max(width, height) > max_dimension:
                scale = max_dimension / max(width, height)
                new_width = int(width * scale)
                new_height = int(height * scale)
                img = img.resize((new_width, new_height), Image.Resampling.LANCZOS)
                logger.info("Scaled image from {}x{} to {}x{} for optimal vision OCR", width, height, new_width, new_height)
            else:
                logger.info("Keeping original image resolution {}x{} for vision OCR", width, height)

            out_buf = io.BytesIO()
            img.save(out_buf, format="JPEG", quality=92, optimize=True)
            return out_buf.getvalue(), "image/jpeg"
    except Exception as exc:
        logger.warning("Image optimization fallback: {}", exc)
        return image_bytes, _guess_image_mime(image_bytes)


def _guess_image_mime(image_bytes: bytes) -> str:
    """Infer MIME type from magic bytes (no Pillow required)."""
    if image_bytes.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if image_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if len(image_bytes) >= 12 and image_bytes.startswith(b"RIFF") and image_bytes[8:12] == b"WEBP":
        return "image/webp"
    return "image/jpeg"


def _clean_extracted_text(text: str) -> str:
    """Strip ends, collapse excessive newlines, preserve commas and wording."""
    s = text.strip()
    s = re.sub(r"\n{3,}", "\n\n", s)
    s = re.sub(r"[ \t]+", " ", s)
    return s.strip()


def _strip_thinking_tags(text: str) -> str:
    """Remove <think>...</think> tags and take pure extracted text."""
    if "</think>" in text:
        text = text.split("</think>")[-1].strip()
    elif "<think>" in text:
        text = re.sub(r"<think>.*$", "", text, flags=re.DOTALL).strip()
    
    if "ingredient" in text.lower() and ("**analyze the image" in text.lower() or "the user wants me" in text.lower()):
        match = re.search(r"(?:ingredients?|contains?|composition?)\s*[:\-]\s*(.+)", text, flags=re.IGNORECASE | re.DOTALL)
        if match:
            text = match.group(0)

    text = re.sub(r"^(?:ingredients?|contains?|composition?)\s*[:\-]\s*", "", text, flags=re.IGNORECASE)
    return text.strip()


async def extract_text_from_image(image_bytes: bytes) -> dict:
    """
    Call Gemini Vision via LiteLLM to extract ingredients from a product photo.

    Returns:
        ``extracted_text`` (``None`` if none found), ``confidence`` (0.0 or 0.95),
        ``found`` (whether a list was detected).
    """
    use_gemini = bool(settings.gemini_api_key.strip())
    use_groq = bool(settings.groq_api_key.strip())

    if not use_gemini and not use_groq:
        logger.error("Neither GEMINI_API_KEY nor GROQ_API_KEY is set; cannot run Vision OCR")
        return {"extracted_text": None, "confidence": 0.0, "found": False}

    opt_bytes, mime = _optimize_image_for_vision(image_bytes, max_dimension=1600)
    b64 = base64.standard_b64encode(opt_bytes).decode("ascii")
    data_url = f"data:{mime};base64,{b64}"

    gemini_key = settings.gemini_api_key.strip()
    groq_key = settings.groq_api_key.strip()

    models_to_try: list[tuple[str, str]] = []
    if gemini_key:
        models_to_try.append(("gemini/gemini-3.5-flash-lite", gemini_key))
        models_to_try.append(("gemini/gemini-3.6-flash", gemini_key))
        models_to_try.append(("gemini/gemini-flash-latest", gemini_key))
    if groq_key:
        models_to_try.append(("groq/qwen/qwen3.6-27b", groq_key))

    messages = [
        {
            "role": "user",
            "content": [
                {"type": "text", "text": OCR_EXTRACTION_PROMPT},
                {"type": "image_url", "image_url": {"url": data_url}},
            ],
        }
    ]

    cleaned_text: str | None = None
    any_model_succeeded = False
    last_error: str | None = None
    for model_name, api_key in models_to_try:
        attempts = 2 if model_name.startswith("gemini/") else 1
        candidate_raw: str | None = None
        for attempt in range(1, attempts + 1):
            try:
                logger.info("Vision OCR calling model={} (attempt {}/{})", model_name, attempt, attempts)
                response = await litellm.acompletion(
                    model=model_name,
                    api_key=api_key,
                    messages=messages,
                    temperature=0.0,
                    max_tokens=800,
                    timeout=15.0,
                )
                candidate_raw = response.choices[0].message.content or ""
                any_model_succeeded = True
                last_error = None
                break
            except Exception as exc:
                err_msg = str(exc)
                last_error = err_msg
                is_transient_503 = (
                    "503" in err_msg
                    or "UNAVAILABLE" in err_msg
                    or "high demand" in err_msg.lower()
                )
                if is_transient_503 and attempt < attempts:
                    logger.warning("Vision OCR transient 503 from {}; retrying in 1.0s...", model_name)
                    await asyncio.sleep(1.0)
                    continue
                logger.warning("Vision OCR model {} failed: {}; trying next model...", model_name, err_msg[:200])
                break

        if candidate_raw is None:
            continue

        stripped_raw = _strip_thinking_tags(candidate_raw)
        stripped = stripped_raw.strip().strip('"').strip("'")
        compact = re.sub(r"\s+", "", stripped.upper())
        if not compact or compact == "NO_INGREDIENTS_FOUND" or "NO_INGREDIENTS_FOUND" in compact:
            logger.info("Vision OCR ({}): NO_INGREDIENTS_FOUND; trying next model for second opinion", model_name)
            continue

        cleaned = _clean_extracted_text(stripped_raw)
        if cleaned:
            cleaned_text = cleaned
            logger.info("Vision OCR ({}): extracted ingredients text (len={})", model_name, len(cleaned))
            break

    if not any_model_succeeded:
        logger.error("All Vision OCR models failed; last_error={}", (last_error or "unknown")[:200])
        return {"extracted_text": None, "confidence": 0.0, "found": False, "error": "provider_unavailable"}

    if not cleaned_text:
        logger.info("Vision OCR: no ingredients list detected across available models")
        return {"extracted_text": None, "confidence": 0.0, "found": False}

    return {
        "extracted_text": cleaned_text,
        "confidence": 0.95,
        "found": True,
    }

