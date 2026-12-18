"""
Guardrail notice for LiteLLM.

Adds a short checklist at the top of each streamed chat reply showing every
guardrail that checked the user's message and what kinds of data were masked before
it was sent to the AI, e.g.:

    > **Company policy check** · 10 of 10 passed
    >
    > - [x] Company names, clients & quotations — masked: client name, quotation no.
    > - [x] PDPA · Personal identifiers
    > - [x] PDPA · Contact information

Only counts and types are shown, never the masked values. The note is removed from
the chat history again before the next request, so the model never sees it.

Settings (env vars on the litellm container):
    GUARDRAIL_NOTICE=off              turn the note off
    GUARDRAIL_NOTICE_DETAIL=count     show only "Checked by N guardrails" (no data types)
"""

from __future__ import annotations

import os
import re
from typing import Any, AsyncGenerator

from litellm._logging import verbose_proxy_logger
from litellm.integrations.custom_logger import CustomLogger
from litellm.types.utils import ModelResponseStream

MARKER = "**Company policy check**"
OLD_MARKER = "🛡️"
# Matches the note we add (a quoted block starting with the marker, then a blank line)
# at the start of an assistant message. Also matches the older one-line note.
NOTE_RE = re.compile(
    r"^\s*> (?:" + re.escape(MARKER) + "|" + re.escape(OLD_MARKER) + r")[^\n]*\n(?:>[^\n]*\n)*\n?"
)

# Friendly names for masked data types. Unknown types fall back to a cleaned-up name.
FRIENDLY = {
    "COMPANY": "company name",
    "CLIENT": "client name",
    "QUOTATION": "quotation no.",
    "PURCHASE_ORDER": "PO no.",
    "EMAIL": "email",
    "EMAIL_ADDRESS": "email",
    "SG_PHONE": "phone number",
    "PHONE_NUMBER": "phone number",
    "SG_NRIC": "NRIC/FIN",
    "SG_FIN": "NRIC/FIN",
    "NRIC": "NRIC/FIN",
    "CREDIT_CARD": "card number",
    "SG_POSTAL_CODE": "postal code",
    "SG_UEN": "UEN",
    "SG_BANK_ACCOUNT": "bank account no.",
    "SG_PASSPORT": "passport no.",
}

# Plain-language name for each guardrail, in the order they are listed.
LABELS = {
    "company-reversible-mask": "Company names, clients, quotations & POs",
    "company-confidential": "Company confidential words",
    "sg-pdpa-personal-identifiers": "PDPA · Personal identifiers",
    "sg-pdpa-pii-identifiers": "PDPA · Other personal details",
    "sg-pdpa-contact-information": "PDPA · Contact information",
    "sg-pdpa-financial-data": "PDPA · Financial data",
    "sg-pdpa-business-identifiers": "PDPA · Business identifiers",
    "sg-pdpa-sensitive-data": "PDPA · Sensitive personal data",
    "sg-pdpa-data-transfer": "PDPA · Overseas data transfer",
    "sg-pdpa-do-not-call": "PDPA · Do Not Call rules",
    "sg-pdpa-profiling-automated-decisions": "PDPA · Profiling & automated decisions",
}
ORDER = list(LABELS)


def _friendly(entity: str) -> str:
    key = re.sub(r"(_REDACTED)$", "", str(entity).upper())
    return FRIENDLY.get(key, key.replace("_", " ").lower())


def _label(guardrail: str) -> str:
    if guardrail in LABELS:
        return LABELS[guardrail]
    name = re.sub(r"^sg-pdpa-", "PDPA · ", guardrail)
    return name.replace("-", " ").capitalize() if name == guardrail else name.replace("-", " ")


def _sort_key(guardrail: str) -> tuple[int, str]:
    return (ORDER.index(guardrail) if guardrail in ORDER else len(ORDER), guardrail)


def _metadata(data: dict) -> dict:
    for key in ("metadata", "litellm_metadata"):
        value = data.get(key)
        if isinstance(value, dict) and "standard_logging_guardrail_information" in value:
            return value
    return data.get("metadata") or {}


def _strip_note(content: Any) -> Any:
    if isinstance(content, str):
        return NOTE_RE.sub("", content, count=1)
    if isinstance(content, list) and content:
        first = content[0]
        if isinstance(first, dict) and isinstance(first.get("text"), str):
            content[0] = {**first, "text": NOTE_RE.sub("", first["text"], count=1)}
    return content


def _has_text(chunk: Any) -> bool:
    try:
        return bool(chunk.choices and chunk.choices[0].delta and chunk.choices[0].delta.content)
    except Exception:
        return False


class GuardrailNotice(CustomLogger):
    def __init__(self) -> None:
        super().__init__()
        self.enabled = os.getenv("GUARDRAIL_NOTICE", "on").lower() not in ("off", "false", "0")
        self.detail = os.getenv("GUARDRAIL_NOTICE_DETAIL", "types").lower()

    # 1) Remove our note from earlier assistant messages so it never reaches the model.
    async def async_pre_call_hook(self, user_api_key_dict, cache, data: dict, call_type):
        try:
            for message in data.get("messages") or []:
                if isinstance(message, dict) and message.get("role") == "assistant":
                    message["content"] = _strip_note(message.get("content"))
        except Exception as e:  # never break a request because of the note
            verbose_proxy_logger.warning("guardrail_notice: strip failed: %s", e)
        return data

    def _should_annotate(self, data: dict) -> bool:
        if not self.enabled or not data.get("stream"):
            return False
        messages = [m for m in (data.get("messages") or []) if isinstance(m, dict)]
        last_user = max((i for i, m in enumerate(messages) if m.get("role") == "user"), default=None)
        if last_user is None:
            return False
        # Show the note once per turn: skip if this turn already produced visible text
        # (later steps of a tool loop). If earlier steps only ran tools, LibreChat showed
        # no text yet, so the note goes on the first step that does reply with text.
        for m in messages[last_user + 1 :]:
            if m.get("role") == "assistant":
                content = m.get("content")
                if isinstance(content, list):
                    content = " ".join(str(p.get("text") or "") for p in content if isinstance(p, dict))
                if str(content or "").strip():
                    return False
        # Skip LibreChat's background conversation-title requests.
        text = str(messages[last_user].get("content") or "") + str(messages[0].get("content") or "")
        if len(messages) <= 2 and not data.get("tools") and re.search(r"\btitle\b", text, re.I):
            if re.search(r"(conversation|concise|5 words|title for)", text, re.I):
                return False
        return True

    def _build_note(self, data: dict) -> str | None:
        meta = _metadata(data)
        infos = [i for i in (meta.get("standard_logging_guardrail_information") or []) if isinstance(i, dict)]
        applied: list[str] = []
        for name in [i.get("guardrail_name") for i in infos] + list(meta.get("applied_guardrails") or []):
            if isinstance(name, str) and name not in applied:
                applied.append(name)
        if not applied:
            return None

        masked: dict[str, list[str]] = {}
        for info in infos:
            name = info.get("guardrail_name")
            for entity, n in (info.get("masked_entity_count") or {}).items():
                kind = _friendly(entity)
                kinds = masked.setdefault(name, [])
                if isinstance(n, int) and n > 0 and kind not in kinds:
                    kinds.append(kind)

        total = len(applied)
        lines = [f"> {MARKER} · {total} of {total} passed"]
        if self.detail == "count":
            return lines[0] + "\n\n"

        lines.append(">")
        for guardrail in sorted(applied, key=_sort_key):
            line = f"> - [x] {_label(guardrail)}"
            if masked.get(guardrail):
                line += " — masked: " + ", ".join(masked[guardrail])
            lines.append(line)
        if not any(masked.values()):
            lines.append(">")
            lines.append("> Nothing needed masking.")
        return "\n".join(lines) + "\n\n"

    # 2) Put the note in front of the streamed reply.
    async def async_post_call_streaming_iterator_hook(
        self, user_api_key_dict, response: Any, request_data: dict
    ) -> AsyncGenerator[Any, None]:
        note = None
        try:
            if self._should_annotate(request_data):
                note = self._build_note(request_data)
        except Exception as e:
            verbose_proxy_logger.warning("guardrail_notice: build failed: %s", e)

        async for chunk in response:
            if note and isinstance(chunk, ModelResponseStream) and _has_text(chunk):
                try:
                    # Prepend to the first text chunk (a separate chunk can be reordered
                    # when another guardrail reassembles the stream).
                    chunk.choices[0].delta.content = note + chunk.choices[0].delta.content
                except Exception as e:
                    verbose_proxy_logger.warning("guardrail_notice: inject failed: %s", e)
                note = None
            yield chunk

proxy_handler_instance = GuardrailNotice()
