"""Fast (<5ms) deterministic multi-dimensional Prompt & Task Analyzer."""

from __future__ import annotations

import re
from typing import Dict, List, Tuple

from ai.analyzer.schema import (
    ComplexityLevel,
    LegacyTaskType,
    PromptAnalysis,
    PromptIntent,
)

# Weighted intent pattern rules: (intent, weight, compiled_regex)
_INTENT_RULES: Tuple[Tuple[PromptIntent, float, re.Pattern[str]], ...] = (
    (
        "debugging",
        3.0,
        re.compile(
            r"\b(bug|error|fix|debug|exception|traceback|stack trace|failing|broken|crash|"
            r"not working|segfault|undefined|nullpointer|timeout|hang|freeze|why is this failing)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "refactoring",
        2.8,
        re.compile(
            r"\b(refactor|clean up|cleanup|simplify|optimize|modularize|decouple|"
            r"improve readability|reduce duplication|rewrite this code)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "code_review",
        2.8,
        re.compile(
            r"\b(code review|review this|audit this|security review|find issues in|"
            r"spot bugs|critique this code|check my code)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "architecture_design",
        2.7,
        re.compile(
            r"\b(architecture|system design|design pattern|schema|database design|"
            r"data flow|scalability|microservices|monorepo|roadmap|tech stack|trade-?offs)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "code_generation",
        2.6,
        re.compile(
            r"\b(implement|write a? ?(?:function|class|script|query|endpoint|component|test|hook)|"
            r"create a? ?(?:api|cli|app|module|parser)|build|generate code|code example|snippet|"
            r"(?:python|rust|typescript|javascript|sql)\s+code)\b|```",
            re.IGNORECASE,
        ),
    ),
    (
        "math_reasoning",
        2.9,
        re.compile(
            r"\b(solve|equation|integral|derivative|matrix|theorem|proof|probability|"
            r"calculate|arithmetic|algebra|geometry|calculus|logic puzzle|evaluate|"
            r"eigenvalue|variance|standard deviation)\b|[=+\-*/^]{2,}|\d+\s*[+\-*/]\s*\d+",
            re.IGNORECASE,
        ),
    ),
    (
        "comparison",
        2.6,
        re.compile(
            r"\b(compare|comparison|difference between|vs\.?|versus|pros and cons|"
            r"better than|which should i choose)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "summarization",
        2.6,
        re.compile(
            r"\b(summarize|summary|tl;?dr|key takeaways|recap|condense|executive summary|"
            r"main points)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "data_extraction",
        2.7,
        re.compile(
            r"\b(extract|parse|convert to json|convert to csv|pull out|scrape|"
            r"structured output|list all entities|tabulate)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "translation",
        2.8,
        re.compile(
            r"\b(translate|translation|in spanish|in french|in german|in hindi|in telugu|"
            r"in japanese|convert to english)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "document_query",
        2.5,
        re.compile(
            r"\b(in this document|from the pdf|according to the file|uploaded file|"
            r"in my notes|cite|page number|section)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "explanation",
        2.2,
        re.compile(
            r"\b(explain|what is|how does|how do|how to|why does|walk me through|"
            r"overview|break down|elucidate|teach me)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "writing_editing",
        2.3,
        re.compile(
            r"\b(proofread|rewrite|edit this|draft an? email|blog post|cover letter|"
            r"essay|tone|grammar|polish this text|documentation)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "brainstorming",
        2.4,
        re.compile(
            r"\b(brainstorm|ideas|suggest names|creative|story|poem|slogan|narrative|"
            r"imagine|dialogue|fiction|character)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "qa_factual",
        1.8,
        re.compile(
            r"\b(who is|when did|where is|define|definition of|capital of|list of)\b",
            re.IGNORECASE,
        ),
    ),
)

_LANGUAGE_PATTERNS: Tuple[Tuple[str, re.Pattern[str]], ...] = (
    ("Python", re.compile(r"\b(python|pytest|unittest|pip|pydantic|fastapi|numpy|pandas)\b", re.IGNORECASE)),
    ("Rust", re.compile(r"\b(rust|cargo|rustc|tokio|serde|tauri|rusqlite)\b", re.IGNORECASE)),
    ("TypeScript", re.compile(r"\b(typescript|tsx|tsc|interface\s+\w+)\b", re.IGNORECASE)),
    ("JavaScript", re.compile(r"\b(javascript|node\.?js|npm|vite|react|jsx)\b", re.IGNORECASE)),
    ("SQL", re.compile(r"\b(sql|sqlite|sqlite-vec|fts5|select\s+.+\s+from|join|pragma)\b", re.IGNORECASE)),
    ("PowerShell", re.compile(r"\b(powershell|pwsh|\.ps1|get-childitem|select-string)\b", re.IGNORECASE)),
    ("Bash", re.compile(r"\b(bash|shell script|sh\b|zsh|grep|awk|sed)\b", re.IGNORECASE)),
    ("C++", re.compile(r"\b(c\+\+|cpp|cmake|msvc|clang)\b", re.IGNORECASE)),
    ("HTML/CSS", re.compile(r"\b(html|css|tailwind|flexbox|grid)\b", re.IGNORECASE)),
)

_DOMAIN_PATTERNS: Tuple[Tuple[str, re.Pattern[str]], ...] = (
    ("systems", re.compile(r"\b(ram|cpu|memory|thread|process|os|windows|kernel|installer|binary)\b", re.IGNORECASE)),
    ("web_ui", re.compile(r"\b(react|ui|ux|component|frontend|dom|css|tailwind|browser|modal)\b", re.IGNORECASE)),
    ("database", re.compile(r"\b(sqlite|database|schema|migration|index|vector|fts5|query)\b", re.IGNORECASE)),
    ("ai_ml", re.compile(r"\b(llm|gguf|llama\.cpp|rag|embedding|onnx|prompt|token|inference|model)\b", re.IGNORECASE)),
    ("math", re.compile(r"\b(equation|integral|derivative|matrix|probability|proof|calculus|algebra)\b", re.IGNORECASE)),
    ("research", re.compile(r"\b(paper|pdf|citation|study|literature|document|abstract)\b", re.IGNORECASE)),
)

_CONSTRAINT_PATTERNS: Tuple[Tuple[str, re.Pattern[str]], ...] = (
    ("format:json", re.compile(r"\b(json|json array|json object)\b", re.IGNORECASE)),
    ("format:table", re.compile(r"\b(table|markdown table|comparison table)\b", re.IGNORECASE)),
    ("format:bullets", re.compile(r"\b(bullet points?|bullets|bulleted list)\b", re.IGNORECASE)),
    ("code_only", re.compile(r"\b(code only|only code|no explanation|without explanation)\b", re.IGNORECASE)),
    ("concise", re.compile(r"\b(concise|brief|short|tl;?dr|succinct|in \d+ words|under \d+ lines)\b", re.IGNORECASE)),
    ("step_by_step", re.compile(r"\b(step[- ]by[- ]step|walkthrough|detailed steps)\b", re.IGNORECASE)),
    ("beginner_friendly", re.compile(r"\b(beginner|eli5|simple terms|plain language|for a newbie)\b", re.IGNORECASE)),
    ("production_grade", re.compile(r"\b(production|edge cases|error handling|tests|type[- ]safe)\b", re.IGNORECASE)),
)

_VAGUE_REF_RE = re.compile(r"\b(this|that|it|above|below|same)\b", re.IGNORECASE)
_MULTI_STEP_RE = re.compile(r"\b(first|then|after that|finally|step 1|1\.|2\.|and also|additionally)\b", re.IGNORECASE)
_MEMORY_CUE_RE = re.compile(r"\b(my |i prefer|remember|earlier|last time|my setup|my project)\b", re.IGNORECASE)


class PromptAnalyzer:
    """Multi-dimensional deterministic prompt analyzer (<5ms CPU latency)."""

    def analyze(self, prompt: str, *, has_rag_context: bool = False) -> PromptAnalysis:
        raw = prompt.strip()
        cleaned = " ".join(raw.split())
        words = cleaned.split()
        word_count = len(words)

        if not cleaned:
            return PromptAnalysis(
                primary_intent="general_chat",
                complexity="low",
                clarity_score=0.0,
                ambiguity_reasons=["Prompt is empty."],
                should_enhance=False,
                recommended_task_type="general",
                word_count=0,
            )

        # 1. Score intents
        scores: Dict[PromptIntent, float] = {}
        for intent, weight, pattern in _INTENT_RULES:
            matches = pattern.findall(cleaned)
            if matches:
                scores[intent] = scores.get(intent, 0.0) + weight + min(len(matches) - 1, 2) * 0.5

        if has_rag_context:
            scores["document_query"] = scores.get("document_query", 0.0) + 1.8

        if scores:
            ranked_intents = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
            primary_intent = ranked_intents[0][0]
            secondary_intents = [
                intent for intent, sc in ranked_intents[1:4] if sc >= 2.0 and intent != primary_intent
            ]
        else:
            primary_intent = "general_chat"
            secondary_intents = []

        # 2. Languages, domains, constraints
        detected_languages = [name for name, pat in _LANGUAGE_PATTERNS if pat.search(raw)]
        detected_domains = [name for name, pat in _DOMAIN_PATTERNS if pat.search(raw)]
        constraints = [name for name, pat in _CONSTRAINT_PATTERNS if pat.search(raw)]

        # 3. Complexity scoring
        has_code_block = "```" in raw or "\n    " in raw
        multi_step_hits = len(_MULTI_STEP_RE.findall(raw))
        clause_count = len([c for c in re.split(r"[.;\n]+", raw) if c.strip()])

        complexity_points = 0
        if word_count >= 25:
            complexity_points += 1
        if word_count >= 65 or "\n" in raw:
            complexity_points += 1
        if has_code_block:
            complexity_points += 1
        if multi_step_hits >= 2 or clause_count >= 3:
            complexity_points += 1
        if len(constraints) >= 2 or len(secondary_intents) >= 1:
            complexity_points += 1
        if primary_intent in ("architecture_design", "debugging", "refactoring", "code_review"):
            complexity_points += 1

        if complexity_points >= 4:
            complexity: ComplexityLevel = "high"
        elif complexity_points >= 2:
            complexity = "medium"
        else:
            complexity = "low"

        # 4. Clarity & ambiguity detection
        ambiguity_reasons: List[str] = []
        clarity = 0.85

        if word_count <= 4:
            clarity -= 0.35
            ambiguity_reasons.append("Very brief prompt; goal or output format may be underspecified.")
        elif word_count <= 8 and not constraints and not has_code_block:
            clarity -= 0.15

        if _VAGUE_REF_RE.search(cleaned) and word_count <= 12 and not has_code_block:
            clarity -= 0.25
            ambiguity_reasons.append("Uses vague reference ('this'/'it') without inline context or code.")

        if primary_intent in ("code_generation", "debugging", "refactoring") and not detected_languages and not has_code_block:
            clarity -= 0.15
            ambiguity_reasons.append("No programming language specified.")

        if constraints:
            clarity += 0.10
        if has_code_block or "\n" in raw:
            clarity += 0.10

        clarity_score = round(max(0.0, min(1.0, clarity)), 2)

        # 5. Context & routing signals
        needs_rag = has_rag_context or primary_intent == "document_query" or "research" in detected_domains
        needs_memory = bool(_MEMORY_CUE_RE.search(cleaned))
        needs_step_by_step = (
            "step_by_step" in constraints
            or complexity == "high"
            or primary_intent in ("math_reasoning", "architecture_design", "debugging")
        )

        # 6. Decide whether enhancement adds value
        already_structured = (
            ("\n" in raw and clarity_score >= 0.85 and word_count >= 25)
            or (len(constraints) >= 2 and clarity_score >= 0.85)
        )
        should_enhance = not already_structured

        # 7. Map to backwards-compatible TaskType for AdaptiveParameterEngine
        recommended_task_type = _map_legacy_task_type(primary_intent, has_rag_context=has_rag_context, detected_languages=detected_languages)

        return PromptAnalysis(
            primary_intent=primary_intent,
            secondary_intents=secondary_intents,
            complexity=complexity,
            clarity_score=clarity_score,
            ambiguity_reasons=ambiguity_reasons,
            detected_languages=detected_languages,
            detected_domains=detected_domains,
            constraints=constraints,
            needs_rag=needs_rag,
            needs_memory=needs_memory,
            needs_step_by_step=needs_step_by_step,
            should_enhance=should_enhance,
            recommended_task_type=recommended_task_type,
            word_count=word_count,
        )


def _map_legacy_task_type(
    intent: PromptIntent,
    *,
    has_rag_context: bool,
    detected_languages: List[str],
) -> LegacyTaskType:
    if intent in ("code_generation", "debugging", "refactoring", "code_review", "architecture_design"):
        return "programming"
    if intent == "math_reasoning":
        return "math_logic"
    if has_rag_context or intent in ("document_query", "summarization", "data_extraction"):
        return "rag_factual"
    if intent in ("brainstorming", "writing_editing"):
        return "creative"
    if detected_languages:
        return "programming"
    return "general"
