"""Decide whether a job board announcement says work is available.

Two strategies, chosen automatically:

* If an Anthropic API key is configured, Claude classifies the transcript.
  This handles real-world phrasing, background noise in the transcript, etc.
* Otherwise, a simple keyword matcher is used. No API key required; good
  enough as a fallback and for offline testing.

Scope is intentionally small (per the brief): we only answer
"is there work or not?" — we do NOT extract individual job details.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Literal

Status = Literal["available", "none", "unclear"]


@dataclass
class Detection:
    status: Status          # "available" | "none" | "unclear"
    reason: str             # short human-readable explanation
    method: str             # "claude" | "keyword"

    @property
    def work_available(self) -> bool:
        return self.status == "available"


# --- Keyword fallback -------------------------------------------------------
# These are deliberately broad. The LLM path is preferred when available.
_POSITIVE_PATTERNS = [
    r"\bwork is available\b",
    r"\bjobs? (?:are )?available\b",
    r"\bwork available\b",
    r"\bthe following (?:jobs?|calls?|openings?)\b",
    r"\bwe have (?:work|jobs?|calls?|openings?)\b",
    r"\b(?:job|dispatch) calls?\b",
    r"\bopenings?\b",
    r"\breport to\b",
    r"\bshow up (?:at|to)\b",
    r"\bnow (?:hiring|dispatching)\b",
]
_NEGATIVE_PATTERNS = [
    r"\bno work\b",
    r"\bno jobs?\b",
    r"\bno calls?\b",
    r"\bno dispatch(?:es)?\b",
    r"\bno openings?\b",
    r"\bnothing (?:available|today|at this time)\b",
    r"\bthere (?:is|are) no\b",
    r"\bcheck back\b",
]


def _has_unnegated_match(patterns: list[str], text: str) -> bool:
    """True if any pattern matches somewhere NOT directly negated by 'no'/'not'.

    This stops phrases like 'no work available' from counting as a positive
    'work available' hit, while still letting a genuinely separate positive
    elsewhere in the message ('...but jobs are available...') count.
    """
    for pattern in patterns:
        for m in re.finditer(pattern, text):
            preceding = text[max(0, m.start() - 5):m.start()]
            if preceding.endswith(("no ", "not ")):
                continue  # this match is negated — ignore it
            return True
    return False


def _keyword_detect(transcript: str) -> Detection:
    text = transcript.lower()
    negatives = [p for p in _NEGATIVE_PATTERNS if re.search(p, text)]
    positives = [_POSITIVE_PATTERNS] if _has_unnegated_match(_POSITIVE_PATTERNS, text) else []

    # A clear negative ("no work today") wins over incidental positive words.
    if negatives and not positives:
        return Detection("none", "Matched no-work phrasing.", "keyword")
    if positives and not negatives:
        return Detection("available", "Matched work-available phrasing.", "keyword")
    if positives and negatives:
        return Detection(
            "unclear",
            "Transcript had both positive and negative phrasing.",
            "keyword",
        )
    return Detection(
        "unclear",
        "No recognizable work/no-work phrasing found.",
        "keyword",
    )


# --- Claude path ------------------------------------------------------------
_SYSTEM_PROMPT = (
    "You read a transcript of a labor union hall's recorded job/dispatch "
    "hotline announcement. Decide only whether the announcement indicates "
    "that work (jobs, calls, dispatches, openings) is currently available. "
    "Do NOT list or describe the jobs. The transcript may be noisy or "
    "imperfect.\n\n"
    "Respond with ONLY a JSON object, no other text:\n"
    '{"status": "available" | "none" | "unclear", "reason": "<one short sentence>"}\n\n'
    '- "available": the announcement says there is work / are jobs / calls.\n'
    '- "none": the announcement says there is no work right now.\n'
    '- "unclear": you genuinely cannot tell (empty, garbled, or ambiguous).'
)


def _parse_claude_json(text: str) -> tuple[Status, str]:
    # Be forgiving: pull the first {...} block out of the response.
    match = re.search(r"\{.*\}", text, re.DOTALL)
    raw = match.group(0) if match else text
    data = json.loads(raw)
    status = str(data.get("status", "unclear")).lower()
    if status not in ("available", "none", "unclear"):
        status = "unclear"
    reason = str(data.get("reason", "")).strip() or "No reason given."
    return status, reason  # type: ignore[return-value]


def _claude_detect(transcript: str, api_key: str, model: str) -> Detection:
    import anthropic

    client = anthropic.Anthropic(api_key=api_key)
    response = client.messages.create(
        model=model,
        max_tokens=256,
        output_config={"effort": "low"},  # a yes/no call doesn't need deep thinking
        system=_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": f"Transcript:\n\"\"\"\n{transcript}\n\"\"\""}],
    )
    if response.stop_reason == "refusal":
        # Safety classifier declined; fall back rather than crash.
        return _keyword_detect(transcript)

    text = next((b.text for b in response.content if b.type == "text"), "")
    try:
        status, reason = _parse_claude_json(text)
    except (json.JSONDecodeError, ValueError):
        return Detection("unclear", f"Could not parse classifier output: {text[:120]!r}", "claude")
    return Detection(status, reason, "claude")  # type: ignore[arg-type]


def detect_work_available(
    transcript: str,
    *,
    anthropic_api_key: str = "",
    model: str = "claude-opus-5-5",
) -> Detection:
    """Classify a transcript. Uses Claude if a key is given, else keywords."""
    transcript = (transcript or "").strip()
    if not transcript:
        return Detection("unclear", "Transcript was empty.", "keyword")

    if anthropic_api_key:
        try:
            return _claude_detect(transcript, anthropic_api_key, model)
        except Exception as exc:  # network/auth/etc. — degrade gracefully
            fallback = _keyword_detect(transcript)
            fallback.reason = f"Claude unavailable ({exc}); used keywords. {fallback.reason}"
            return fallback

    return _keyword_detect(transcript)
