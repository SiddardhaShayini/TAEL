import { Bot, CheckCircle2, FileCode2, Lock, Search, ShieldCheck } from "lucide-react";

const PLANNED_CAPABILITIES = [
  {
    icon: CheckCircle2,
    title: "Sequential Task Planning",
    description:
      "Breaks complex user requests into 2–8 inspectable steps before any action runs.",
  },
  {
    icon: ShieldCheck,
    title: "Explicit Permission Gates",
    description:
      "Every file write, terminal command, or network action requires explicit Allow / Deny approval.",
  },
  {
    icon: FileCode2,
    title: "Workspace-Scoped Coding",
    description:
      "Read, search, explain, and edit files inside user-approved directories with diff previews.",
  },
  {
    icon: Search,
    title: "Local Research & Audit Log",
    description:
      "Synthesizes local RAG documents sequentially and records every decision in an immutable audit log.",
  },
];

export function AgentPreviewView() {
  return (
    <div className="flex h-full items-center justify-center overflow-y-auto p-6">
      <div className="w-full max-w-2xl space-y-6 rounded-lg border border-border bg-secondary/20 p-6">
        <div className="flex items-start justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-lg border border-border bg-background">
              <Bot className="h-5 w-5 text-foreground" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h2 className="text-lg font-semibold">TAEL Agent</h2>
                <span className="rounded-full border border-border bg-secondary px-2 py-0.5 text-[11px] font-medium text-muted-foreground">
                  Coming Soon &bull; v6.1
                </span>
              </div>
              <p className="text-xs text-muted-foreground">
                Controlled, sequential, local-first task execution built on tael-core.
              </p>
            </div>
          </div>
        </div>

        <div className="grid gap-3 sm:grid-cols-2">
          {PLANNED_CAPABILITIES.map(({ icon: Icon, title, description }) => (
            <div
              key={title}
              className="space-y-1.5 rounded-md border border-border bg-background p-3.5 text-xs"
            >
              <div className="flex items-center gap-2 font-medium">
                <Icon className="h-4 w-4 text-muted-foreground" />
                <span>{title}</span>
              </div>
              <p className="text-[11px] leading-relaxed text-muted-foreground">{description}</p>
            </div>
          ))}
        </div>

        <div className="flex items-center gap-2 rounded-md border border-border bg-background px-3.5 py-2.5 text-[11px] text-muted-foreground">
          <Lock className="h-3.5 w-3.5 shrink-0" />
          <span>
            Engineered for 8 GB RAM CPU-only hardware: strictly one tool runs at a time, sharing the
            active GGUF model with zero background daemons.
          </span>
        </div>
      </div>
    </div>
  );
}
