import { AlertTriangle, FolderLock, ShieldAlert, ShieldCheck, X } from "lucide-react";
import type { AgentPermissionChoice, AgentPermissionRequest } from "@/types/tael";

interface PermissionModalProps {
  request: AgentPermissionRequest | null;
  busy?: boolean;
  onDecision: (decision: AgentPermissionChoice) => void;
}

const RISK_STYLES: Record<AgentPermissionRequest["risk_level"], string> = {
  low: "border-emerald-500/30 bg-emerald-500/10 text-emerald-600 dark:text-emerald-400",
  medium: "border-amber-500/30 bg-amber-500/10 text-amber-600 dark:text-amber-400",
  high: "border-orange-500/30 bg-orange-500/10 text-orange-600 dark:text-orange-400",
  critical: "border-red-500/30 bg-red-500/10 text-red-600 dark:text-red-400",
};

export function PermissionModal({ request, busy = false, onDecision }: PermissionModalProps) {
  if (!request) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4 backdrop-blur-xs"
      role="dialog"
      aria-modal="true"
      aria-labelledby="tael-permission-title"
    >
      <div className="w-full max-w-md space-y-4 rounded-lg border border-border bg-background p-5 shadow-xl">
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-md border border-border bg-secondary/40">
              <ShieldAlert className="h-4 w-4 text-amber-500" />
            </div>
            <div>
              <h3 id="tael-permission-title" className="text-sm font-semibold">
                Agent Permission Required
              </h3>
              <p className="text-[11px] text-muted-foreground">
                Step {request.step_index} &bull; Sequential Execution Gate
              </p>
            </div>
          </div>
          <button
            type="button"
            disabled={busy}
            onClick={() => onDecision("deny")}
            className="rounded-md p-1 text-muted-foreground hover:bg-secondary hover:text-foreground disabled:opacity-50"
            aria-label="Deny and close"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="space-y-2.5 rounded-md border border-border bg-secondary/20 p-3 text-xs">
          <div className="flex items-center justify-between gap-2">
            <span className="font-mono font-medium text-foreground">{request.tool_name}</span>
            <span
              className={`rounded-full border px-2 py-0.5 text-[10px] font-medium uppercase ${
                RISK_STYLES[request.risk_level]
              }`}
            >
              {request.risk_level} risk
            </span>
          </div>
          <p className="text-[11px] leading-relaxed text-muted-foreground">{request.reason}</p>
          <div className="flex flex-wrap items-center gap-2 pt-1 text-[11px] text-muted-foreground">
            <span className="rounded border border-border bg-background px-1.5 py-0.5 font-mono">
              permission: {request.permission}
            </span>
            {request.workspace && (
              <span className="inline-flex items-center gap-1 rounded border border-border bg-background px-1.5 py-0.5 font-mono">
                <FolderLock className="h-3 w-3" />
                {request.workspace}
              </span>
            )}
          </div>
        </div>

        {request.risk_level === "critical" && (
          <div className="flex items-center gap-2 rounded-md border border-red-500/30 bg-red-500/10 px-3 py-2 text-[11px] text-red-600 dark:text-red-400">
            <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
            <span>High-impact action. Denying will halt the current agent run immediately.</span>
          </div>
        )}

        <div className="flex flex-col gap-2 pt-1 sm:flex-row sm:justify-end">
          <button
            type="button"
            disabled={busy}
            onClick={() => onDecision("deny")}
            className="rounded-md border border-border bg-background px-3 py-1.5 text-xs font-medium text-foreground hover:bg-secondary disabled:opacity-50"
          >
            Deny
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => onDecision("allow_once")}
            className="rounded-md border border-border bg-secondary px-3 py-1.5 text-xs font-medium text-foreground hover:bg-secondary/80 disabled:opacity-50"
          >
            Allow Once
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => onDecision("allow_session")}
            className="inline-flex items-center justify-center gap-1.5 rounded-md bg-primary px-3 py-1.5 text-xs font-medium text-primary-foreground hover:opacity-90 disabled:opacity-50"
          >
            <ShieldCheck className="h-3.5 w-3.5" />
            Allow for Session
          </button>
        </div>
      </div>
    </div>
  );
}
