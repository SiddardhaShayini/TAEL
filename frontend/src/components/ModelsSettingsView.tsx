import { useEffect, useState } from "react";
import { Activity, Cpu, FolderOpen, FolderUp, Info, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { isTauriRuntime, taelIpc } from "@/lib/ipc";
import type {
  HardwareSnapshot,
  LocalModelInfo,
  ModelHealth,
  ModelInspectResult,
} from "@/types/tael";

interface ModelsViewProps {
  models: LocalModelInfo[];
  modelHealth: ModelHealth;
  hardware: HardwareSnapshot | null;
  busy: boolean;
  onRefreshModels: () => void;
  onLoadModel: (filePath: string) => void;
  onUnloadModel: () => void;
}

const COMPAT_BADGE: Record<"fits" | "tight" | "exceeds", { label: string; cls: string }> = {
  fits: {
    label: "Fits RAM",
    cls: "border-emerald-500/40 bg-emerald-500/10 text-emerald-600 dark:text-emerald-400",
  },
  tight: {
    label: "Tight (n_ctx=2048)",
    cls: "border-amber-500/40 bg-amber-500/10 text-amber-600 dark:text-amber-400",
  },
  exceeds: {
    label: "Exceeds RAM",
    cls: "border-red-500/40 bg-red-500/10 text-red-600 dark:text-red-400",
  },
};

export function ModelsView({
  models,
  modelHealth,
  hardware,
  busy,
  onRefreshModels,
  onLoadModel,
  onUnloadModel,
}: ModelsViewProps) {
  const [inspected, setInspected] = useState<Record<string, ModelInspectResult>>({});
  const [modelsDir, setModelsDir] = useState<string>("");

  useEffect(() => {
    if (!isTauriRuntime()) return;
    void taelIpc
      .getModelsDir()
      .then(setModelsDir)
      .catch(() => {});
  }, []);

  const inspectOne = async (id: string, filePath: string) => {
    const res = await taelIpc.inspectModelWithCompatibility(filePath);
    setInspected((prev) => ({ ...prev, [id]: res }));
  };

  const inspectAll = async () => {
    for (const m of models) {
      await inspectOne(m.id, m.file_path);
    }
  };

  return (
    <div className="h-full overflow-y-auto p-6">
      <div className="mx-auto max-w-3xl space-y-6">
        <div className="flex items-center justify-between gap-4">
          <div>
            <h2 className="text-lg font-semibold">Local GGUF Models</h2>
            <p className="text-xs text-muted-foreground">
              Browse any quantized `.gguf` file from any folder, or place models in{" "}
              <code className="rounded bg-secondary px-1 py-0.5 text-[11px]">
                {modelsDir || "ai/models/"}
              </code>
              . Switching models automatically unloads the active model first to protect 8 GB RAM.
            </p>
          </div>
          <div className="flex shrink-0 gap-2">
            {models.length > 0 && (
              <Button
                size="sm"
                variant="outline"
                onClick={() => void inspectAll()}
                disabled={busy}
                title="Inspect GGUF headers and check RAM compatibility"
              >
                <Info className="h-3.5 w-3.5" />
                Inspect All
              </Button>
            )}
            <Button
              size="sm"
              variant="outline"
              disabled={busy}
              onClick={() => void taelIpc.openModelsFolder()}
              title="Open the TAEL models folder in Explorer"
            >
              <FolderUp className="h-3.5 w-3.5" />
              Open Folder
            </Button>
            <Button
              size="sm"
              variant="outline"
              disabled={busy}
              onClick={() => {
                void taelIpc.pickGgufFile().then((picked) => {
                  if (picked) onLoadModel(picked);
                });
              }}
            >
              <FolderOpen className="h-3.5 w-3.5" />
              Browse GGUF...
            </Button>
            <Button size="sm" variant="outline" onClick={onRefreshModels} disabled={busy}>
              <RefreshCw className="h-3.5 w-3.5" />
              Refresh
            </Button>
          </div>
        </div>

        {hardware && (
          <div className="flex items-center justify-between rounded-md border border-border bg-secondary/20 px-4 py-2.5 text-xs">
            <div className="flex items-center gap-2">
              <Activity className="h-3.5 w-3.5 text-muted-foreground" />
              <span>
                Available RAM: <strong>{hardware.available_ram_mb.toFixed(0)} MB</strong> &bull;
                Process RSS: <strong>{hardware.process_rss_mb.toFixed(0)} MB</strong> &bull; CPU:{" "}
                <strong>{hardware.cpu_percent.toFixed(0)}%</strong>
              </span>
            </div>
            <span className="rounded border border-border bg-background px-2 py-0.5 text-[11px] font-medium">
              Tier: {hardware.tier}
            </span>
          </div>
        )}

        <div className="rounded-md border border-border p-4 text-xs">
          <div className="flex items-center justify-between">
            <div>
              <p className="font-medium">
                Active Model: {modelHealth.loaded ? modelHealth.model_name : "None loaded"}
              </p>
              {modelHealth.loaded && (
                <p className="text-muted-foreground">
                  n_ctx={modelHealth.context_length} &bull; threads={modelHealth.threads} &bull;
                  RSS={modelHealth.rss_mb?.toFixed(0)} MB
                </p>
              )}
            </div>
            {modelHealth.loaded && (
              <Button size="sm" variant="outline" onClick={onUnloadModel} disabled={busy}>
                Unload Model
              </Button>
            )}
          </div>
        </div>

        <div className="divide-y divide-border rounded-md border border-border">
          {models.length === 0 ? (
            <p className="p-4 text-xs text-muted-foreground">
              No `.gguf` files found yet. Click <strong>Browse GGUF...</strong> to load a model from
              any folder, or drop `.gguf` files into{" "}
              <code className="rounded bg-secondary px-1 py-0.5 text-[11px]">
                {modelsDir || "ai/models/"}
              </code>
              .
            </p>
          ) : (
            models.map((m) => {
              const normLoadedPath = (modelHealth.model_path || "").replace(/\\/g, "/").toLowerCase();
              const normItemPath = m.file_path.replace(/\\/g, "/").toLowerCase();
              const isCurrent =
                modelHealth.loaded &&
                (normLoadedPath === normItemPath || modelHealth.model_name === `${m.name}.gguf`);
              const info = inspected[m.id];
              const compat = info?.compatibility;
              const badge = compat ? COMPAT_BADGE[compat.status] : null;
              return (
                <div key={m.id} className="flex items-center justify-between gap-3 px-4 py-3 text-xs">
                  <div className="flex min-w-0 items-center gap-2.5">
                    <Cpu className="h-4 w-4 shrink-0 text-muted-foreground" />
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <p className="truncate font-medium">{m.name}</p>
                        {badge && (
                          <span
                            className={`rounded border px-1.5 py-0.5 text-[10px] font-medium ${badge.cls}`}
                            title={compat?.reason}
                          >
                            {badge.label}
                          </span>
                        )}
                      </div>
                      <p className="truncate text-[11px] text-muted-foreground">
                        {m.file_path} &bull; {m.size_mb} MB
                        {info &&
                          ` • ${info.metadata.architecture} • ${info.metadata.quantization} • Est. ~${info.metadata.estimated_ram_mb} MB`}
                      </p>
                    </div>
                  </div>
                  <div className="flex shrink-0 items-center gap-2">
                    <Button
                      size="sm"
                      variant="ghost"
                      disabled={busy}
                      onClick={() => void inspectOne(m.id, m.file_path)}
                      title="Inspect GGUF metadata & RAM fit"
                    >
                      <Info className="h-3.5 w-3.5" />
                      Inspect
                    </Button>
                    <Button
                      size="sm"
                      variant={isCurrent ? "secondary" : "default"}
                      disabled={busy || isCurrent}
                      onClick={() => onLoadModel(m.file_path)}
                    >
                      {isCurrent
                        ? "Loaded"
                        : busy
                          ? "Switching..."
                          : modelHealth.loaded
                            ? "Swap"
                            : "Load"}
                    </Button>
                  </div>
                </div>
              );
            })
          )}
        </div>

        {Object.values(inspected).length > 0 && (
          <div className="space-y-2 rounded-md border border-border p-4 text-xs">
            <h3 className="font-semibold">GGUF Inspection &amp; RAM Compatibility</h3>
            {Object.values(inspected).map(({ metadata: meta, compatibility: compat }) => (
              <div key={meta.file_path} className="space-y-0.5 text-muted-foreground">
                <p>
                  <span className="font-medium text-foreground">{meta.filename}</span> &bull;{" "}
                  {meta.architecture} &bull; {meta.quantization} &bull; ctx={meta.context_length}{" "}
                  &bull; Est. RAM ~{meta.estimated_ram_mb} MB
                </p>
                {compat && <p className="text-[11px]">{compat.reason}</p>}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
