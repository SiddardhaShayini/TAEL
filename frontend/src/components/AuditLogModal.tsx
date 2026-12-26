import { Download, RefreshCw, ShieldCheck, X } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { taelIpc } from "@/lib/ipc";
import type { AuditLogEntry } from "@/types/tael";

interface AuditLogModalProps {
  open: boolean;
  onClose: () => void;
}

export function AuditLogModal({ open, onClose }: AuditLogModalProps) {
  const [entries, setEntries] = useState<AuditLogEntry[]>([]);
  const [loading, setLoading] = useState(false);
  const [exportStatus, setExportStatus] = useState<string | null>(null);

  const loadEntries = useCallback(async () => {
    setLoading(true);
    try {
      const items = await taelIpc.listAuditLog(100);
      setEntries(items);
    } catch {
      setEntries([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (open) {
      void loadEntries();
      setExportStatus(null);
    }
  }, [open, loadEntries]);

  if (!open) return null;

  const handleExport = async (fmt: "json" | "csv") => {
    try {
      const res = await taelIpc.exportAuditLog(fmt, 200);
      const blob = new Blob([res.content], {
        type: fmt === "json" ? "application/json" : "text/csv",
      });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `tael-audit-log.${fmt}`;
      a.click();
      URL.revokeObjectURL(url);
      setExportStatus(`Exported ${fmt.toUpperCase()}`);
    } catch (err) {
      setExportStatus(err instanceof Error ? err.message : "Export failed");
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4 backdrop-blur-xs"
      role="dialog"
      aria-modal="true"
      aria-labelledby="tael-audit-title"
    >
      <div className="flex max-h-[82vh] w-full max-w-3xl flex-col rounded-lg border border-border bg-background shadow-xl">
        <div className="flex items-center justify-between border-b border-border px-4 py-3">
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-muted-foreground" />
            <h3 id="tael-audit-title" className="text-sm font-semibold">
              Security &amp; Agent Audit Log
            </h3>
            <span className="rounded bg-secondary px-1.5 py-0.5 text-[10px] text-muted-foreground">
              Append-Only
            </span>
          </div>
          <div className="flex items-center gap-2">
            {exportStatus && (
              <span className="text-[11px] text-muted-foreground">{exportStatus}</span>
            )}
            <button
              type="button"
              onClick={() => void handleExport("json")}
              className="inline-flex items-center gap-1 rounded border border-border px-2 py-1 text-[11px] hover:bg-secondary"
            >
              <Download className="h-3 w-3" />
              JSON
            </button>
            <button
              type="button"
              onClick={() => void handleExport("csv")}
              className="inline-flex items-center gap-1 rounded border border-border px-2 py-1 text-[11px] hover:bg-secondary"
            >
              <Download className="h-3 w-3" />
              CSV
            </button>
            <button
              type="button"
              onClick={() => void loadEntries()}
              className="rounded p-1 text-muted-foreground hover:bg-secondary hover:text-foreground"
              aria-label="Refresh audit log"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            </button>
            <button
              type="button"
              onClick={onClose}
              className="rounded p-1 text-muted-foreground hover:bg-secondary hover:text-foreground"
              aria-label="Close audit log"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        <div className="flex-1 overflow-y-auto p-4">
          {entries.length === 0 ? (
            <p className="py-8 text-center text-xs text-muted-foreground">
              {loading ? "Loading audit entries..." : "No audit log entries recorded yet."}
            </p>
          ) : (
            <table className="w-full border-collapse text-left text-[11px]">
              <thead>
                <tr className="border-b border-border text-muted-foreground">
                  <th className="py-1.5 pr-3 font-medium">Time</th>
                  <th className="py-1.5 pr-3 font-medium">Action</th>
                  <th className="py-1.5 pr-3 font-medium">Tool</th>
                  <th className="py-1.5 pr-3 font-medium">Decision</th>
                  <th className="py-1.5 font-medium">Detail</th>
                </tr>
              </thead>
              <tbody>
                {entries.map((entry) => (
                  <tr key={entry.id} className="border-b border-border/50">
                    <td className="py-1.5 pr-3 font-mono text-[10px] text-muted-foreground">
                      {entry.created_at}
                    </td>
                    <td className="py-1.5 pr-3 font-medium">{entry.action}</td>
                    <td className="py-1.5 pr-3 font-mono">{entry.tool_name ?? "-"}</td>
                    <td className="py-1.5 pr-3">
                      <span className="rounded border border-border bg-secondary/40 px-1.5 py-0.5 font-mono text-[10px]">
                        {entry.decision}
                      </span>
                    </td>
                    <td className="py-1.5 text-muted-foreground">{entry.detail ?? "-"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </div>
  );
}
