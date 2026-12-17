from collections.abc import Callable, Sequence
import asyncio
import json
import logging
import re
from typing import Any, TypeVar
import uuid

from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage
from pydantic import BaseModel, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from api.core.config import settings
from api.core.errors import BadGatewayError
from api.integrations import llm
from api.integrations.parsers import PPTX_MIME
from api.services import ai_usage_service
from api.services.retrieval_service import RetrievedChunk

logger = logging.getLogger(__name__)

SchemaT = TypeVar("SchemaT", bound=BaseModel)

_CODE_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL | re.IGNORECASE)


def format_location(mime: str, page_or_slide: int) -> str:
    if mime == PPTX_MIME:
        return f"Slide {page_or_slide}"
    return f"p.{page_or_slide}"


def build_source_catalog(
    chunks: Sequence[RetrievedChunk],
) -> tuple[str, dict[str, dict[str, Any]]]:
    """Format retrieved chunks as numbered [S#] blocks without any user PII."""
    blocks: list[str] = []
    catalog: dict[str, dict[str, Any]] = {}
    for idx, chunk in enumerate(chunks, start=1):
        label = f"S{idx}"
        location = format_location(chunk.mime, chunk.page_or_slide)
        catalog[label] = {
            "label": label,
            "material_id": str(chunk.material_id),
            "filename": chunk.filename,
            "mime": chunk.mime,
            "page_or_slide": chunk.page_or_slide,
        }
        blocks.append(f"[{label}] {chunk.filename} · {location}\n{chunk.content.strip()}")
    return "\n\n---\n\n".join(blocks), catalog


def _extract_json_text(raw: Any) -> str:
    content = getattr(raw, "content", raw)
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and isinstance(item.get("text"), str):
                parts.append(item["text"])
        text = "\n".join(parts)
    else:
        text = str(content)

    text = text.strip()
    fence = _CODE_FENCE_RE.search(text)
    if fence:
        text = fence.group(1).strip()

    if not text.startswith("{") and not text.startswith("["):
        start_obj = text.find("{")
        end_obj = text.rfind("}")
        if start_obj != -1 and end_obj > start_obj:
            text = text[start_obj : end_obj + 1]
    return text


def _supports_native_structured_output(model: Any) -> bool:
    llm_type = getattr(model, "_llm_type", "")
    if llm_type in {"fake-list-chat-model", "fake-study-chat"}:
        return False
    cls_name = type(model).__name__.lower()
    if "fake" in cls_name:
        return False
    return hasattr(model, "with_structured_output")


async def _invoke_structured(
    model: Any,
    schema_cls: type[SchemaT],
    messages: list[BaseMessage],
) -> SchemaT:
    if _supports_native_structured_output(model):
        try:
            structured = model.with_structured_output(schema_cls)
            result = await asyncio.wait_for(
                structured.ainvoke(messages),
                timeout=settings.llm_timeout_seconds,
            )
            if isinstance(result, schema_cls):
                return result
            if isinstance(result, dict):
                return schema_cls.model_validate(result)
        except NotImplementedError:
            pass

    schema_json = json.dumps(schema_cls.model_json_schema(), ensure_ascii=True)
    json_messages: list[BaseMessage] = [
        SystemMessage(
            content=(
                f"{messages[0].content}\n\n"
                "Return ONLY valid JSON matching this schema (no extra prose):\n"
                f"{schema_json}"
            )
        ),
        *messages[1:],
    ]
    raw = await asyncio.wait_for(
        model.ainvoke(json_messages),
        timeout=settings.llm_timeout_seconds,
    )
    extracted = _extract_json_text(raw)
    return schema_cls.model_validate_json(extracted)


async def generate_structured(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    schema_cls: type[SchemaT],
    system_prompt: str,
    user_prompt: str,
    validator: Callable[[SchemaT], tuple[bool, str | None]] | None = None,
    count_usage: bool = True,
) -> tuple[SchemaT, int]:
    """Shared UC-11 structured generation helper: quota check, structured output, validation + 1 retry, usage count."""
    await ai_usage_service.check_quota(db, user_id)

    messages: list[BaseMessage] = [
        SystemMessage(content=system_prompt),
        HumanMessage(content=user_prompt),
    ]

    model = llm.get_chat_model()
    last_error: Exception | None = None
    parsed: SchemaT | None = None

    for attempt in range(2):
        try:
            candidate = await _invoke_structured(model, schema_cls, messages)
        except (ValidationError, json.JSONDecodeError, ValueError) as exc:
            last_error = exc
            logger.warning("Structured generation validation error on attempt %d: %s", attempt + 1, exc)
            if attempt == 0:
                messages = [
                    SystemMessage(content=system_prompt),
                    HumanMessage(
                        content=(
                            f"{user_prompt}\n\n"
                            "Your previous response did not match the required JSON structure. "
                            "Please fix the formatting and return valid JSON strictly matching the schema."
                        )
                    ),
                ]
                continue
            raise BadGatewayError(
                "Could not generate valid study material right now. Please try again."
            ) from exc
        except Exception as exc:
            logger.warning("Structured generation LLM call failed.", exc_info=True)
            raise BadGatewayError(
                "Could not reach the AI service right now. Please try again."
            ) from exc

        if validator is None:
            parsed = candidate
            break

        is_valid, feedback = validator(candidate)
        if is_valid:
            parsed = candidate
            break

        if attempt == 0:
            messages = [
                SystemMessage(content=system_prompt),
                HumanMessage(
                    content=(
                        f"{user_prompt}\n\n"
                        f"Your previous output had validation issues: {feedback or 'invalid items'}. "
                        "Regenerate cleanly fixing all issues."
                    )
                ),
            ]
            parsed = candidate
            continue
        parsed = candidate

    if parsed is None:
        raise BadGatewayError("Could not generate valid study material right now. Please try again.") from last_error

    if count_usage:
        used = await ai_usage_service.record_usage(db, user_id)
        remaining = max(0, settings.ai_daily_quota - used)
    else:
        quota_status = await ai_usage_service.get_quota_status(db, user_id)
        remaining = quota_status.remaining

    return parsed, remaining
