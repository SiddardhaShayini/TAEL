"""Token-budgeted ContextBuilder for TAEL AI v5 (TAEL_Vision_Plan.md §10)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Sequence

from ai.prompts.system_prompt import TAEL_SYSTEM_PROMPT, format_chat_messages


def estimate_tokens(text: str) -> int:
    """Conservative, dependency-free token estimator (~4 chars/token + framing)."""
    if not text:
        return 0
    return max(1, (len(text) + 3) // 4 + 2)


@dataclass
class BuiltContext:
    """Result of assembling a token-bounded prompt."""

    messages: List[Dict[str, str]]
    rendered_prompt: str
    total_input_tokens: int
    available_input_budget: int
    trimmed_history_turns: int
    trimmed_rag_chunks: int
    trimmed_memories: int


class ContextBuilder:
    """Assembles inference context in strict priority order within n_ctx budget.

    Priority order:
      1. System Prompt
      2. Approved User Prompt
      3. Active Memories (if enabled)
      4. Retrieved RAG Chunks
      5. Rolling Conversation History (oldest turns trimmed first)
    """

    def __init__(self, token_counter: Optional[Callable[[str], int]] = None) -> None:
        self._count_tokens = token_counter or estimate_tokens

    def build(
        self,
        user_prompt: str,
        *,
        system_prompt: str = TAEL_SYSTEM_PROMPT,
        memories: Sequence[str] = (),
        rag_chunks: Sequence[str] = (),
        history: Sequence[Dict[str, str]] = (),
        context_length: int = 4096,
        reserved_output_tokens: int = 1024,
    ) -> BuiltContext:
        budget = max(128, context_length - max(64, reserved_output_tokens))

        # 1. System Prompt (always included)
        sys_block = system_prompt.strip()
        sys_tokens = self._count_tokens(sys_block)

        # 2. Approved User Prompt (always included; clip if larger than remaining budget)
        clean_user = user_prompt.strip()
        max_user_budget = max(32, budget - sys_tokens)
        user_tokens = self._count_tokens(clean_user)
        if user_tokens > max_user_budget and clean_user:
            # Approximate ~4 chars/token to clip cleanly within budget
            max_chars = max(32, (max_user_budget - 2) * 4)
            clean_user = clean_user[:max_chars].rstrip()
            user_tokens = self._count_tokens(clean_user)
        remaining = max(0, budget - sys_tokens - user_tokens)

        # 3. Active Memories (bounded)
        kept_memories: List[str] = []
        trimmed_memories = 0
        if memories and remaining > 0:
            header_tokens = self._count_tokens("Relevant user memories:")
            if remaining > header_tokens:
                mem_budget = remaining
                used = header_tokens
                for mem in memories:
                    line = f"- {mem.strip()}"
                    t = self._count_tokens(line)
                    if used + t <= mem_budget:
                        kept_memories.append(line)
                        used += t
                    else:
                        trimmed_memories += 1
                if kept_memories:
                    remaining -= used
            else:
                trimmed_memories = len(memories)
        else:
            trimmed_memories = len(memories)

        # 4. Retrieved RAG Chunks (bounded)
        kept_rag: List[str] = []
        trimmed_rag = 0
        if rag_chunks and remaining > 0:
            header_tokens = self._count_tokens("Retrieved local document context:")
            if remaining > header_tokens:
                used = header_tokens
                for idx, chunk in enumerate(rag_chunks, start=1):
                    block = f"[Doc {idx}] {chunk.strip()}"
                    t = self._count_tokens(block)
                    if used + t <= remaining:
                        kept_rag.append(block)
                        used += t
                    else:
                        trimmed_rag += 1
                if kept_rag:
                    remaining -= used
            else:
                trimmed_rag = len(rag_chunks)
        else:
            trimmed_rag = len(rag_chunks)

        # 5. Rolling Conversation History (keep newest turns, trim oldest first)
        kept_history_rev: List[Dict[str, str]] = []
        trimmed_history = 0
        for turn in reversed(list(history)):
            content = turn.get("content", "").strip()
            role = turn.get("role", "user").strip().lower()
            if not content:
                continue
            t = self._count_tokens(content)
            if t <= remaining:
                kept_history_rev.append({"role": role, "content": content})
                remaining -= t
            else:
                trimmed_history += 1
        kept_history = list(reversed(kept_history_rev))

        # Assemble final messages list
        system_sections = [sys_block]
        if kept_memories:
            system_sections.append("Relevant user memories:\n" + "\n".join(kept_memories))
        if kept_rag:
            system_sections.append("Retrieved local document context:\n" + "\n".join(kept_rag))

        messages: List[Dict[str, str]] = [
            {"role": "system", "content": "\n\n".join(system_sections)},
            *kept_history,
            {"role": "user", "content": clean_user},
        ]

        rendered = format_chat_messages(messages)
        total_tokens = sum(self._count_tokens(m["content"]) for m in messages)

        return BuiltContext(
            messages=messages,
            rendered_prompt=rendered,
            total_input_tokens=total_tokens,
            available_input_budget=budget,
            trimmed_history_turns=trimmed_history,
            trimmed_rag_chunks=trimmed_rag,
            trimmed_memories=trimmed_memories,
        )
