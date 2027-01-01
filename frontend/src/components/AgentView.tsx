import {
  Bot,
  CheckCircle2,
  CircleDot,
  FolderOpen,
  History,
  Loader2,
  Play,
  RefreshCw,
  ShieldAlert,
  Sparkles,
  Square,
  Trash2,
  Wrench,
  XCircle,
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { AuditLogModal } from "@/components/AuditLogModal";
import { PermissionModal } from "@/components/PermissionModal";
import { isTauriRuntime, taelIpc } from "@/lib/ipc";
import type {
  AgentPermissionChoice,
  AgentPermissionRequest,
  AgentRunStatus,
  AgentState,
  PersistedAgentRun,
  ToolManifest,
} from "@/types/tael";

const STATE_BADGE: Record<AgentState, string> = {
  Idle: "border-border bg-secondary text-muted-foreground",
  Planning: "border-blue-500/30 bg-blue-500/10 text-blue-600 dark:text-blue-400",
  WaitingApproval: "border-amber-500/30 bg-amber-500/10 text-amber-600 dark:text-amber-400",
  Running: "border-blue-500/30 bg-blue-500/10 text-blue-600 dark:text-blue-400",
  WaitingPermission: "border-amber-500/30 bg-amber-500/10 text-amber-600 dark:text-amber-400",
  Paused: "border-border bg-secondary text-muted-foreground",
  Completed: "border-emerald-500/30 bg-emerald-500/10 text-emerald-600 dark:text-emerald-400",
  Cancelled: "border-border bg-secondary text-muted-foreground",
  Failed: "border-red-500/30 bg-red-500/10 text-red-600 dark:text-red-400",
};

export function AgentView() {
  const [workspace, setWorkspace] = useState<string>("");
  const [goal, setGoal] = useState("");
  const [useRag, setUseRag] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [run, setRun] = useState<AgentRunStatus | null>(null);
  const [summary, setSummary] = useState<string>("");
  const [tools, setTools] = useState<ToolManifest[]>([]);
  const [showTools, setShowTools] = useState(false);
  const [showHistory, setShowHistory] = useState(false);
  const [runHistory, setRunHistory] = useState<PersistedAgentRun[]>([]);
  const [progressLabel, setProgressLabel] = useState<string | null>(null);
  const [auditOpen, setAuditOpen] = useState(false);
  const [permissionReq, setPermissionReq] = useState<AgentPermissionRequest | null>(null);

  const loadTools = useCallback(async () => {
    if (!isTauriRuntime()) return;
    try {
      setTools(await taelIpc.agentListTools());
    } catch {
      // ignore if worker still initializing
    }
  }, []);

  const loadRunHistory = useCallback(async () => {
    if (!isTauriRuntime()) return;
    try {
      const rows = await taelIpc.agentListRuns(25);
      setRunHistory(rows as unknown as PersistedAgentRun[]);
    } catch {
      // ignore if worker still initializing
    }
  }, []);

  useEffect(() => {
    void loadTools();
    void loadRunHistory();
    if (!isTauriRuntime()) return;
    let unlistenPerm: (() => void) | undefined;
    let unlistenStep: (() => void) | undefined;
    let unlistenProgress: (() => void) | undefined;

    void taelIpc
      .onAgentPermissionRequest((req) => {
        setPermissionReq(req);
        setProgressLabel("Waiting for your approval…");
      })
      .then((fn) => {
        unlistenPerm = fn;
      });

    void taelIpc
      .onProgress((ev) => {
        if (ev.scope === "agent") {
          setProgressLabel(ev.label);
        }
      })
      .then((fn) => {
        unlistenProgress = fn;
      });

    void taelIpc
      .onAgentStep((payload) => {
        setRun((prev) => {
          if (!prev || prev.run_id !== payload.run_id) return prev;
          return {
            ...prev,
            plan: {
              ...prev.plan,
              steps: prev.plan.steps.map((s) =>
                s.step_index === payload.step.step_index ? payload.step : s
              ),
            },
          };
        });
      })
      .then((fn) => {
        unlistenStep = fn;
      });

    return () => {
      unlistenPerm?.();
      unlistenStep?.();
      unlistenProgress?.();
    };
  }, [loadTools, loadRunHistory]);

  const handlePickWorkspace = async () => {
    setError(null);
    try {
      const picked = await taelIpc.pickWorkspaceFolder();
      if (picked) setWorkspace(picked);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to select workspace folder.");
    }
  };

  const applyResultPayload = (res: Record<string, unknown>) => {
    const state = (res.state as AgentState | undefined) ?? "Completed";
    const plan = res.plan as AgentRunStatus["plan"] | undefined;
    const ctx = res.context as Record<string, unknown> | undefined;
    const pendingPerm = (ctx?.pending_permission as AgentPermissionRequest | null | undefined) ?? null;

    setSummary(String(res.summary ?? ""));
    if (res.error) setError(String(res.error));
    if (pendingPerm) setPermissionReq(pendingPerm);

    setRun((prev) => ({
      run_id: String(ctx?.run_id ?? prev?.run_id ?? ""),
      state,
      plan: plan ?? prev!.plan,
      memories_used: (res.memories_used as string[]) ?? prev?.memories_used ?? [],
      tool_results:
        (res.tool_results as Array<Record<string, unknown>>) ?? prev?.tool_results ?? [],
      prepared_prompt: String(res.prepared_prompt ?? prev?.prepared_prompt ?? ""),
    }));
  };

  const handlePlan = async () => {
    const trimmed = goal.trim();
    if (!trimmed) return;
    setBusy(true);
    setError(null);
    setSummary("");
    setPermissionReq(null);
    try {
      const status = await taelIpc.agentPlan({
        goal: trimmed,
        workspace: workspace.trim() || undefined,
        useRag,
      });
      setRun(status);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to generate plan.");
    } finally {
      setBusy(false);
    }
  };

  const handleApprove = async () => {
    if (!run) return;
    setBusy(true);
    setError(null);
    try {
      const res = await taelIpc.agentApprove(run.run_id, true);
      applyResultPayload(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Execution failed.");
    } finally {
      setBusy(false);
    }
  };

  const handleRegenerate = async () => {
    if (!run) return;
    setBusy(true);
    setError(null);
    try {
      const next = await taelIpc.agentRegenerate(run.run_id);
      setRun(next);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to regenerate plan.");
    } finally {
      setBusy(false);
    }
  };

  const handleCancel = async () => {
    if (!run) return;
    setBusy(true);
    try {
      const next = await taelIpc.agentCancel(run.run_id);
      setRun(next);
      setPermissionReq(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to cancel run.");
    } finally {
      setBusy(false);
    }
  };

  const handlePermissionDecision = async (decision: AgentPermissionChoice) => {
    if (!run) return;
    setBusy(true);
    setPermissionReq(null);
    try {
      const res = await taelIpc.agentPermissionRespond(run.run_id, decision);
      applyResultPayload(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Permission response failed.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex h-full flex-col overflow-hidden">
      <header className="flex items-center justify-between border-b border-border px-6 py-3">
        <div className="flex items-center gap-2.5">
          <Bot className="h-5 w-5 text-foreground" />
          <div>
            <div className="flex items-center gap-2">
              <h2 className="text-sm font-semibold">TAEL Agent</h2>
              <span className="rounded-full border border-border bg-secondary px-2 py-0.5 text-[10px] font-medium text-muted-foreground">
                v6.2 Sequential
              </span>
              {run && (
                <span
                  className={`rounded-full border px-2 py-0.5 text-[10px] font-medium ${
                    STATE_BADGE[run.state]
                  }`}
                >
                  {run.state}
                </span>
              )}
            </div>
            <p className="text-[11px] text-muted-foreground">
              Workspace-scoped, permission-gated sequential task execution.
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => {
              const next = !showHistory;
              setShowHistory(next);
              if (next) void loadRunHistory();
            }}
            className="inline-flex items-center gap-1.5 rounded-md border border-border bg-background px-2.5 py-1.5 text-xs hover:bg-secondary"
          >
            <History className="h-3.5 w-3.5" />
            Runs ({runHistory.length})
          </button>
          <button
            type="button"
            onClick={() => setShowTools((prev) => !prev)}
            className="inline-flex items-center gap-1.5 rounded-md border border-border bg-background px-2.5 py-1.5 text-xs hover:bg-secondary"
          >
            <Wrench className="h-3.5 w-3.5" />
            Tools ({tools.length})
          </button>
          <button
            type="button"
            onClick={() => setAuditOpen(true)}
            className="inline-flex items-center gap-1.5 rounded-md border border-border bg-background px-2.5 py-1.5 text-xs hover:bg-secondary"
          >
            <ShieldAlert className="h-3.5 w-3.5" />
            Audit Log
          </button>
        </div>
      </header>

      <div className="flex-1 space-y-4 overflow-y-auto p-6">
        <div className="rounded-lg border border-border bg-secondary/20 p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex min-w-0 flex-1 items-center gap-2">
              <button
                type="button"
                onClick={() => void handlePickWorkspace()}
                className="inline-flex shrink-0 items-center gap-1.5 rounded-md border border-border bg-background px-3 py-1.5 text-xs font-medium hover:bg-secondary"
              >
                <FolderOpen className="h-3.5 w-3.5" />
                Select Workspace
              </button>
              <span className="truncate font-mono text-[11px] text-muted-foreground">
                {workspace || "No workspace selected (required for file tools)"}
              </span>
            </div>
            <label className="flex items-center gap-1.5 text-xs text-muted-foreground">
              <input
                type="checkbox"
                checked={useRag}
                onChange={(e) => setUseRag(e.target.checked)}
                className="rounded border-border"
              />
              Include Local RAG
            </label>
          </div>

          <div className="flex gap-2">
            <input
              type="text"
              value={goal}
              onChange={(e) => setGoal(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !busy) void handlePlan();
              }}
              placeholder="Describe a coding or local research task (e.g. 'Search workspace for SQLite migrations')..."
              className="flex-1 rounded-md border border-border bg-background px-3 py-2 text-xs outline-none focus:ring-1 focus:ring-ring"
            />
            <button
              type="button"
              disabled={busy || !goal.trim()}
              onClick={() => void handlePlan()}
              className="inline-flex items-center gap-1.5 rounded-md bg-primary px-4 py-2 text-xs font-medium text-primary-foreground hover:opacity-90 disabled:opacity-50"
            >
              {busy ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <Sparkles className="h-3.5 w-3.5" />
              )}
              Plan Task
            </button>
          </div>
        </div>

        {showHistory && (
          <div className="rounded-lg border border-border bg-background p-4">
            <h3 className="mb-2 text-xs font-semibold">Saved Agent Runs</h3>
            {runHistory.length === 0 ? (
              <p className="text-[11px] text-muted-foreground">No saved runs yet.</p>
            ) : (
              <ul className="space-y-1.5">
                {runHistory.map((item) => (
                  <li
                    key={item.id}
                    className="flex items-center justify-between gap-2 rounded border border-border bg-secondary/15 px-3 py-2 text-xs"
                  >
                    <button
                      type="button"
                      onClick={() => {
                        void taelIpc.agentStatus(item.id).then((st) => {
                          setRun(st);
                          setSummary(item.summary ?? "");
                        });
                      }}
                      className="min-w-0 flex-1 text-left"
                    >
                      <div className="truncate font-medium">{item.goal}</div>
                      <div className="text-[10px] text-muted-foreground">
                        {item.state} &bull; {item.updated_at}
                      </div>
                    </button>
                    <button
                      type="button"
                      title="Delete saved run"
                      onClick={() => {
                        void taelIpc.agentDeleteRun(item.id).then(() => loadRunHistory());
                      }}
                      className="rounded p-1 text-muted-foreground hover:bg-secondary hover:text-foreground"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}

        {showTools && tools.length > 0 && (
          <div className="rounded-lg border border-border bg-background p-4">
            <h3 className="mb-2 text-xs font-semibold">Registered v6.1 Tools</h3>
            <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
              {tools.map((t) => (
                <div
                  key={t.name}
                  className="rounded border border-border bg-secondary/20 p-2.5 text-[11px]"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono font-medium">{t.name}</span>
                    <span className="rounded border border-border bg-background px-1.5 py-0.5 text-[10px] text-muted-foreground">
                      {t.permission} &bull; {t.risk_level}
                    </span>
                  </div>
                  <p className="mt-1 text-muted-foreground">{t.description}</p>
                </div>
              ))}
            </div>
          </div>
        )}

        {progressLabel && (
          <div
            role="status"
            aria-live="polite"
            className="flex items-center gap-2 rounded-md border border-border bg-secondary/20 px-3 py-2 text-xs text-muted-foreground"
          >
            <Loader2 className={`h-3.5 w-3.5 ${busy ? "animate-spin" : ""}`} />
            <span>{progressLabel}</span>
          </div>
        )}

        {error && (
          <div className="flex items-center gap-2 rounded-md border border-red-500/30 bg-red-500/10 px-3 py-2 text-xs text-red-600 dark:text-red-400">
            <ShieldAlert className="h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {run && (
          <div className="space-y-4 rounded-lg border border-border bg-background p-4">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border pb-3">
              <div>
                <h3 className="text-xs font-semibold">
                  Execution Plan ({run.plan.estimated_steps} steps)
                </h3>
                <p className="text-[11px] text-muted-foreground">{run.plan.goal}</p>
              </div>
              <div className="flex items-center gap-2">
                {run.state === "WaitingApproval" && (
                  <>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void handleRegenerate()}
                      className="inline-flex items-center gap-1 rounded-md border border-border px-2.5 py-1.5 text-xs hover:bg-secondary disabled:opacity-50"
                    >
                      <RefreshCw className="h-3.5 w-3.5" />
                      Regenerate
                    </button>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void handleApprove()}
                      className="inline-flex items-center gap-1 rounded-md bg-primary px-3 py-1.5 text-xs font-medium text-primary-foreground hover:opacity-90 disabled:opacity-50"
                    >
                      <Play className="h-3.5 w-3.5" />
                      Approve &amp; Run
                    </button>
                  </>
                )}
                {(run.state === "WaitingApproval" ||
                  run.state === "Running" ||
                  run.state === "WaitingPermission" ||
                  run.state === "Paused") && (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void handleCancel()}
                    className="inline-flex items-center gap-1 rounded-md border border-border px-2.5 py-1.5 text-xs hover:bg-secondary disabled:opacity-50"
                  >
                    <Square className="h-3.5 w-3.5" />
                    Cancel
                  </button>
                )}
              </div>
            </div>

            <ol className="space-y-2">
              {run.plan.steps.map((step) => (
                <li
                  key={step.step_index}
                  className="flex items-start justify-between gap-3 rounded-md border border-border bg-secondary/15 px-3 py-2 text-xs"
                >
                  <div className="flex items-start gap-2.5">
                    {step.status === "completed" ? (
                      <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-500" />
                    ) : step.status === "failed" ? (
                      <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-500" />
                    ) : step.status === "running" ? (
                      <Loader2 className="mt-0.5 h-4 w-4 shrink-0 animate-spin text-blue-500" />
                    ) : (
                      <CircleDot className="mt-0.5 h-4 w-4 shrink-0 text-muted-foreground" />
                    )}
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="font-medium">Step {step.step_index}</span>
                        <span className="rounded border border-border bg-background px-1.5 py-0.5 font-mono text-[10px]">
                          {step.tool}
                        </span>
                      </div>
                      <p className="mt-0.5 text-[11px] text-muted-foreground">{step.reason}</p>
                    </div>
                  </div>
                  <span className="text-[10px] uppercase text-muted-foreground">{step.status}</span>
                </li>
              ))}
            </ol>

            {summary && (
              <div className="rounded-md border border-emerald-500/30 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-700 dark:text-emerald-300">
                {summary}
              </div>
            )}

            {run.tool_results.length > 0 && (
              <details className="rounded-md border border-border bg-secondary/15 p-3">
                <summary className="cursor-pointer text-xs font-medium text-muted-foreground hover:text-foreground">
                  Activity details ({run.tool_results.length})
                </summary>
                <div className="mt-2 space-y-2">
                  {run.tool_results.map((tr, i) => (
                    <pre
                      key={`${String(tr.tool_name)}-${i}`}
                      className="max-h-48 overflow-auto rounded-md border border-border bg-secondary/30 p-2.5 font-mono text-[11px]"
                    >
                      {JSON.stringify(tr, null, 2)}
                    </pre>
                  ))}
                </div>
              </details>
            )}
          </div>
        )}
      </div>

      <PermissionModal
        request={permissionReq}
        busy={busy}
        onDecision={(d) => void handlePermissionDecision(d)}
      />
      <AuditLogModal open={auditOpen} onClose={() => setAuditOpen(false)} />
    </div>
  );
}
