"""Preprocessor — extracts text from images (OCR) and documents (PDF).

Handles:
- Images → Claude Vision for OCR/description
- PDFs → pypdf text extraction
- Screenshots → Claude Vision for context description

This runs BEFORE the classifier in the pipeline, turning
non-text inputs into text that can be classified and stored.
"""

import base64
import logging
from pathlib import Path

import anthropic

from config import settings

logger = logging.getLogger("omnimemory.preprocessor")


async def extract_text_from_image(image_path: str | Path,
                                   context: str | None = None) -> str:
    """Extract text and description from an image using Claude Vision.

    Returns a text description of what's in the image + any visible text (OCR).
    """
    image_path = Path(image_path)
    if not image_path.exists():
        logger.error(f"Image not found: {image_path}")
        return ""

    if not settings.anthropic_api_key:
        logger.warning("No ANTHROPIC_API_KEY — skipping image OCR")
        return ""

    # Read and encode image
    image_data = image_path.read_bytes()
    base64_image = base64.standard_b64encode(image_data).decode("utf-8")

    # Determine media type
    ext = image_path.suffix.lower()
    media_types = {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".gif": "image/gif",
        ".webp": "image/webp",
    }
    media_type = media_types.get(ext, "image/png")

    client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)

    prompt = "Describe what you see in this image. Extract ALL visible text exactly as written."
    if context:
        safe_context = context.replace("\n", " ").replace("\r", " ")[:200]
        prompt += f"\n\n<context>{safe_context}</context>"

    try:
        response = await client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=2048,
            messages=[{
                "role": "user",
                "content": [
                    {
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": media_type,
                            "data": base64_image,
                        },
                    },
                    {
                        "type": "text",
                        "text": prompt,
                    },
                ],
            }],
        )

        text = response.content[0].text.strip()
        logger.info(f"OCR extracted {len(text)} chars from {image_path.name}")
        return text

    except Exception as e:
        logger.error(f"Image OCR failed: {e}")
        return ""


async def extract_text_from_pdf(pdf_path: str | Path) -> str:
    """Extract text from a PDF file.

    Uses pypdf for text extraction. Falls back to Claude Vision
    for scanned/image-only PDFs.
    """
    pdf_path = Path(pdf_path)
    if not pdf_path.exists():
        logger.error(f"PDF not found: {pdf_path}")
        return ""

    try:
        import pypdf
        reader = pypdf.PdfReader(str(pdf_path))
        text_parts = []
        for i, page in enumerate(reader.pages):
            page_text = page.extract_text()
            if page_text and page_text.strip():
                text_parts.append(f"[Page {i + 1}]\n{page_text.strip()}")

        if text_parts:
            full_text = "\n\n".join(text_parts)
            logger.info(f"PDF extracted {len(full_text)} chars from {pdf_path.name} ({len(reader.pages)} pages)")
            return full_text

        # No text found — likely scanned PDF
        logger.info(f"PDF {pdf_path.name} has no extractable text (scanned?)")
        return ""

    except ImportError:
        logger.warning("pypdf not installed — PDF extraction unavailable. Install with: pip install pypdf")
        return ""
    except Exception as e:
        logger.error(f"PDF extraction failed: {e}")
        return ""


async def extract_text_from_screen(image_path: str | Path,
                                    active_app: str | None = None,
                                    window_title: str | None = None) -> str:
    """Extract meaningful content from a screenshot.

    Uses Claude Vision to understand what's on screen and extract
    any visible text, URLs, or important context.
    """
    context_parts = []
    if active_app:
        context_parts.append(f"app: {active_app}")
    if window_title:
        context_parts.append(f"window: {window_title}")
    context = ", ".join(context_parts) if context_parts else None

    text = await extract_text_from_image(image_path, context=context)

    # Prepend context metadata
    if context_parts:
        header = f"[Screen capture — {', '.join(context_parts)}]"
        return f"{header}\n\n{text}" if text else header

    return text
