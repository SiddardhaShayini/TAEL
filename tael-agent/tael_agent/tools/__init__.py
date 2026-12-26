"""Built-in TAEL v6.1 Workspace Coding & Local RAG Research tool manifests."""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional

from tael_core.rag import RagPipeline
from tael_core.security import PathGuard

from tael_agent.registry import ToolManifest
from tael_agent.tool_runner import AgentToolRunner
from tael_agent.tools.research_tools import tool_rag_research
from tael_agent.tools.workspace_tools import (
    tool_explain_code,
    tool_list_dir,
    tool_read_file,
    tool_search_code,
    tool_write_file,
)


def register_builtin_v61_tools(
    runner: AgentToolRunner,
    *,
    get_guard: Callable[[], Optional[PathGuard]],
    rag_pipeline: RagPipeline,
    on_rag_refs: Optional[Callable[[List[Dict[str, Any]]], None]] = None,
    llm_explain_fn: Optional[Callable[[str], str]] = None,
) -> None:
    """Register the frozen v6.1 workspace coding & local research tools."""
    runner.register_manifest(
        ToolManifest(
            name="read_file",
            category="filesystem",
            description="Read a text file inside the approved workspace.",
            permission="file_read",
            risk_level="low",
            requires_workspace=True,
            destructive=False,
        ),
        handler=lambda args: tool_read_file(args, get_guard=get_guard),
    )
    runner.register_manifest(
        ToolManifest(
            name="write_file",
            category="filesystem",
            description="Write or preview a unified diff for a file inside the approved workspace.",
            permission="file_write",
            risk_level="high",
            requires_workspace=True,
            destructive=True,
        ),
        handler=lambda args: tool_write_file(args, get_guard=get_guard),
    )
    runner.register_manifest(
        ToolManifest(
            name="list_dir",
            category="filesystem",
            description="List files and subdirectories inside the approved workspace.",
            permission="file_read",
            risk_level="low",
            requires_workspace=True,
            destructive=False,
        ),
        handler=lambda args: tool_list_dir(args, get_guard=get_guard),
    )
    runner.register_manifest(
        ToolManifest(
            name="search_code",
            category="code",
            description="Search source files inside the approved workspace.",
            permission="file_read",
            risk_level="low",
            requires_workspace=True,
            destructive=False,
        ),
        handler=lambda args: tool_search_code(args, get_guard=get_guard),
    )
    runner.register_manifest(
        ToolManifest(
            name="explain_code",
            category="code",
            description="Inspect a workspace source file and summarize its structure.",
            permission="file_read",
            risk_level="low",
            requires_workspace=True,
            destructive=False,
        ),
        handler=lambda args: tool_explain_code(
            args, get_guard=get_guard, llm_explain_fn=llm_explain_fn
        ),
    )
    runner.register_manifest(
        ToolManifest(
            name="rag_research",
            category="research",
            description="Search local indexed documents via Hybrid RAG with citations.",
            permission="rag_read",
            risk_level="low",
            requires_workspace=False,
            destructive=False,
        ),
        handler=lambda args: tool_rag_research(
            args, rag_pipeline=rag_pipeline, on_rag_refs=on_rag_refs
        ),
    )


__all__ = [
    "register_builtin_v61_tools",
    "tool_explain_code",
    "tool_list_dir",
    "tool_rag_research",
    "tool_read_file",
    "tool_search_code",
    "tool_write_file",
]
