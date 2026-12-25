"""Conversational fact & preference extractor for TAEL AI v5 Memory System."""

from __future__ import annotations

from dataclasses import dataclass
import json
import re
from typing import List, Literal, Optional, Sequence

from ai.providers.base import GenerationConfig, IModelProvider

MemoryCategory = Literal["personal", "long_term", "preference"]


@dataclass(frozen=True)
class ExtractedFact:
    """Candidate memory extracted from a user utterance."""

    category: MemoryCategory
    content: str
    source_type: Literal["auto_pattern", "auto_llm"] = "auto_pattern"
    confidence: float = 0.9


# Words that commonly follow "I am / I'm" in transient states rather than identity facts.
_TRANSIENT_I_AM_PREFIXES = (
    "trying",
    "testing",
    "looking",
    "getting",
    "having",
    "doing",
    "going",
    "running",
    "seeing",
    "getting",
    "wondering",
    "asking",
    "checking",
    "thinking",
    "sure",
    "sorry",
    "good",
    "fine",
    "okay",
    "ok",
    "ready",
    "done",
    "back",
    "here",
    "stuck",
    "confused",
    "tired",
    "busy",
    "happy",
    "glad",
    "able",
    "unable",
    "not ",
)

_PERSONAL_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bmy name is\s+([A-Za-z][A-Za-z\s'-]{1,40})", re.IGNORECASE),
    re.compile(r"\bcall me\s+([A-Za-z][A-Za-z\s'-]{1,30})", re.IGNORECASE),
    re.compile(r"\b[Ii](?:'m| am)\s+([A-Z][a-z]{1,25}(?:\s+[A-Z][a-z]{1,25})?)\b"),
    re.compile(
        r"\bi(?:'m| am)\s+(?:a|an)\s+([A-Za-z0-9][A-Za-z0-9\s,/+#'-]{2,60})",
        re.IGNORECASE,
    ),
    re.compile(
        r"\bi work (?:as|at|in|for)\s+([A-Za-z0-9][A-Za-z0-9\s,&.'-]{2,60})",
        re.IGNORECASE,
    ),
    re.compile(r"\bmy (?:job|role|profession|title) is\s+([A-Za-z0-9\s,&/'-]{2,60})", re.IGNORECASE),
    re.compile(r"\bi (?:study|am studying|'m studying)\s+([A-Za-z0-9\s,&/'-]{2,60})", re.IGNORECASE),
    re.compile(
        r"\bi (?:live in|am from|'m from|am based in|'m based in)\s+([A-Za-z0-9,\s'-]{2,60})",
        re.IGNORECASE,
    ),
    re.compile(r"\bmy (?:timezone|time zone|native language) is\s+([A-Za-z0-9_/+:\s'-]{2,40})", re.IGNORECASE),
    re.compile(r"\bi speak\s+([A-Za-z,\s]{2,50})", re.IGNORECASE),
    re.compile(
        r"\b(?:remember|note)(?:\s+that)?\s+my\s+(?:name|email|location|city|country|role|job|birthday|age)\s+is\s+([^.!?]{2,80})",
        re.IGNORECASE,
    ),
)

_EXPLICIT_LONG_TERM_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bremember(?:\s+that)?\s+(.{4,180})", re.IGNORECASE),
    re.compile(r"\bnote(?:\s+that)?\s+(.{4,180})", re.IGNORECASE),
    re.compile(r"\bkeep in mind(?:\s+that)?\s+(.{4,180})", re.IGNORECASE),
    re.compile(r"\bdon'?t forget(?:\s+that)?\s+(.{4,180})", re.IGNORECASE),
    re.compile(r"\b(?:save|store|memorize)\s+(?:this|that)?[:\s]+(.{4,180})", re.IGNORECASE),
)

_PREFERENCE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bi prefer\s+(.{3,140})", re.IGNORECASE),
    re.compile(r"\bi(?:'d| would) rather\s+(.{3,140})", re.IGNORECASE),
    re.compile(r"\bi (?:like|love|enjoy)\s+(?:using\s+)?(.{3,120})", re.IGNORECASE),
    re.compile(r"\bi (?:dislike|hate|avoid)\s+(.{3,120})", re.IGNORECASE),
    re.compile(r"\bmy favorite\s+(.{3,120})", re.IGNORECASE),
    re.compile(r"\balways\s+(?:use|respond|reply|answer|write|include|keep|format)\s+(.{3,140})", re.IGNORECASE),
    re.compile(r"\bnever\s+(?:use|include|suggest|recommend|add)\s+(.{3,140})", re.IGNORECASE),
    re.compile(r"\bplease\s+(?:keep|make|write)\s+(?:responses?|answers?|outputs?|replies)\s+(.{3,120})", re.IGNORECASE),
)

_ENVIRONMENT_LONG_TERM_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"\bi(?:'m| am)?\s*(?:using|use|running|run)\s+([A-Za-z0-9][A-Za-z0-9\s.+#'/_-]{2,80})",
        re.IGNORECASE,
    ),
    re.compile(
        r"\bmy (?:os|operating system|system|laptop|pc|machine|computer|project|stack|app)\s+(?:is|has|uses|runs)\s+([^.!?]{3,120})",
        re.IGNORECASE,
    ),
    re.compile(
        r"\bi(?:'m| am)\s+(?:building|developing|working on|creating)\s+([^.!?]{3,120})",
        re.IGNORECASE,
    ),
)

_CLAUSE_SPLIT_RE = re.compile(r"[.!?\n]+|(?:\s+(?:and|but)\s+(?=(?:i|my|always|never|remember|note)\b))", re.IGNORECASE)


def _clean_fact(raw: str) -> str:
    fact = " ".join(raw.strip().split())
    fact = fact.strip(" .,;:\"'")
    return fact


def _is_valid_clause_fact(fact: str, *, allow_question: bool = False) -> bool:
    if len(fact) < 5 or len(fact) > 220:
        return False
    if not allow_question and fact.endswith("?"):
        return False
    lowered = fact.lower()
    if lowered.startswith(("what ", "how ", "why ", "when ", "where ", "who ", "can you ", "could you ")):
        return False
    return True


def extract_facts_deterministic(text: str) -> List[ExtractedFact]:
    """Extract personal, preference, and long-term facts from natural user text."""
    normalized = " ".join(text.strip().split())
    if not normalized:
        return []

    clauses = [c.strip() for c in _CLAUSE_SPLIT_RE.split(normalized) if c.strip()]
    if not clauses:
        clauses = [normalized]

    results: List[ExtractedFact] = []
    seen_lower: set[str] = set()

    def _add(category: MemoryCategory, raw_fact: str, confidence: float = 0.9) -> None:
        fact = _clean_fact(raw_fact)
        if not _is_valid_clause_fact(fact):
            return
        key = f"{category}:{fact.lower()}"
        if key not in seen_lower:
            seen_lower.add(key)
            results.append(
                ExtractedFact(
                    category=category,
                    content=fact,
                    source_type="auto_pattern",
                    confidence=confidence,
                )
            )

    for clause in clauses:
        if clause.endswith("?"):
            continue

        # 1. Personal facts
        for idx, pattern in enumerate(_PERSONAL_PATTERNS):
            match = pattern.search(clause)
            if not match:
                continue
            captured = match.group(1).strip() if match.lastindex else match.group(0)
            if idx == 2:  # "I'm <CapitalizedName>"
                if captured.lower().startswith(_TRANSIENT_I_AM_PREFIXES):
                    continue
            if idx == 3:  # "I'm a/an <role>"
                if captured.lower().startswith(("bit ", "little ", "lot ", "fan ")):
                    continue
            _add("personal", match.group(0), confidence=0.92)

        # 2. Explicit memory triggers ("remember that...", "note that...", "save this:...")
        for pattern in _EXPLICIT_LONG_TERM_PATTERNS:
            match = pattern.search(clause)
            if match:
                inner = _clean_fact(match.group(1))
                # If the explicit trigger contains a personal statement, store in personal too/instead.
                if re.search(r"\bmy (?:name|location|city|country|job|role|birthday)\b", inner, re.IGNORECASE):
                    _add("personal", inner, confidence=0.95)
                else:
                    _add("long_term", inner, confidence=0.95)

        # 3. Preferences ("I prefer...", "Always use...", "I like...")
        for pattern in _PREFERENCE_PATTERNS:
            match = pattern.search(clause)
            if match:
                _add("preference", match.group(0), confidence=0.9)

        # 4. Environment / project facts ("I use Windows 11", "I'm building TAEL AI")
        for pattern in _ENVIRONMENT_LONG_TERM_PATTERNS:
            match = pattern.search(clause)
            if match:
                _add("long_term", match.group(0), confidence=0.85)

    return results


def extract_facts_with_llm(
    text: str,
    provider: Optional[IModelProvider],
    *,
    max_tokens: int = 96,
) -> List[ExtractedFact]:
    """Optional bounded local-LLM fact extraction for nuanced statements."""
    if provider is None or not provider.health().get("loaded"):
        return []
    cleaned = " ".join(text.strip().split())
    if len(cleaned.split()) < 4:
        return []

    prompt = (
        "[SYSTEM]\n"
        "Extract durable user facts or preferences from the message below as a JSON array. "
        'Each item must be {"category": "personal"|"preference"|"long_term", "fact": "..."}. '
        "Return [] if there are no durable facts. Output JSON only.\n\n"
        f"[USER]\n{cleaned}\n\n[ASSISTANT]\n"
    )
    raw = provider.generate(
        prompt,
        GenerationConfig(temperature=0.0, top_p=0.9, max_tokens=max_tokens, threads=2),
    ).strip()

    start = raw.find("[")
    end = raw.rfind("]")
    if start == -1 or end == -1 or end <= start:
        return []

    try:
        parsed = json.loads(raw[start : end + 1])
    except json.JSONDecodeError:
        return []

    if not isinstance(parsed, list):
        return []

    facts: List[ExtractedFact] = []
    for item in parsed[:5]:
        if not isinstance(item, dict):
            continue
        cat = str(item.get("category", "")).strip()
        fact = _clean_fact(str(item.get("fact", "")))
        if cat not in ("personal", "preference", "long_term"):
            continue
        if not _is_valid_clause_fact(fact):
            continue
        facts.append(
            ExtractedFact(
                category=cat,  # type: ignore[arg-type]
                content=fact,
                source_type="auto_llm",
                confidence=0.8,
            )
        )
    return facts
