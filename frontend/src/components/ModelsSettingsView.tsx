import { useState } from "react";
import { Cpu, Download, FolderOpen, Info, RefreshCw, RotateCcw, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { taelIpc } from "@/lib/ipc";
import type { AdaptiveSettings, GgufMetadata, LocalModelInfo, ModelHealth } from "@/types/tael";

interface ModelsViewProps {
  models: LocalModelInfo[];
  modelHealth: ModelHealth;
  busy: boolean;
  onRefreshModels: () => void;
  onLoadModel: (filePath: string) => void;
  onUnloadModel: () => void;
}

export function ModelsView({
  models,
  modelHealth,
  busy,
  onRefreshModels,
  onLoadModel,
  onUnloadModel,
}: ModelsViewProps) {
  const [inspected, setInspected] = useState<Record<string, GgufMetadata>>({});
  return (
    <div className="h-full overflow-y-auto p-6">
      <div className="mx-auto max-w-3xl space-y-6">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-lg font-semibold">Local GGUF Models</h2>
            <p className="text-xs text-muted-foreground">
              Place any quantized `.gguf` model in `ai/models/` (Ministral, Qwen, Gemma, Phi, SmolLM).
              Only one model is loaded at a time to protect 8 GB RAM.
            </p>
          </div>
          <div className="flex gap-2">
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
            <p className="p-4 text-xs text-muted-foreground">No `.gguf` files found in `ai/models/`.</p>
          ) : (
            models.map((m) => {
              const isCurrent = modelHealth.loaded && modelHealth.model_name === `${m.name}.gguf`;
              return (
                <div key={m.id} className="flex items-center justify-between px-4 py-3 text-xs">
                  <div className="flex items-center gap-2.5">
                    <Cpu className="h-4 w-4 text-muted-foreground" />
                    <div>
                      <p className="font-medium">{m.name}</p>
                      <p className="text-[11px] text-muted-foreground">
                        {m.file_path} &bull; {m.size_mb} MB
                      </p>
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <Button
                      size="sm"
                      variant="ghost"
                      disabled={busy}
                      onClick={() => {
                        void taelIpc.inspectModel(m.file_path).then((meta) =>
                          setInspected((prev) => ({ ...prev, [m.id]: meta }))
                        );
                      }}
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
                      {isCurrent ? "Loaded" : busy ? "Loading..." : "Load"}
                    </Button>
                  </div>
                </div>
              );
            })
          )}
        </div>

        {Object.values(inspected).length > 0 && (
          <div className="space-y-2 rounded-md border border-border p-4 text-xs">
            <h3 className="font-semibold">GGUF Inspection</h3>
            {Object.values(inspected).map((meta) => (
              <p key={meta.file_path} className="text-muted-foreground">
                <span className="font-medium text-foreground">{meta.filename}</span> &bull;{" "}
                {meta.architecture} &bull; {meta.quantization} &bull; ctx={meta.context_length} &bull;
                Est. RAM ~{meta.estimated_ram_mb} MB
              </p>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

interface SettingsViewProps {
  settings: AdaptiveSettings;
  onChange: (next: AdaptiveSettings) => void;
  tomlConfig: Record<string, unknown> | null;
  onResetDefaults?: () => Promise<void>;
  onWipeAllData?: () => Promise<void>;
  onOpenWizard?: () => void;
}

export function SettingsView({
  settings,
  onChange,
  tomlConfig,
  onResetDefaults,
  onWipeAllData,
  onOpenWizard,
}: SettingsViewProps) {
  const [diagStatus, setDiagStatus] = useState<string | null>(null);
  const [checksumStatus, setChecksumStatus] = useState<string | null>(null);
  return (
    <div className="h-full overflow-y-auto p-6">
      <div className="mx-auto max-w-3xl space-y-6">
        <div>
          <h2 className="text-lg font-semibold">Settings</h2>
          <p className="text-xs text-muted-foreground">
            Configure Prompt Enhancement, Adaptive Parameters, and view TOML/SQLite configuration.
          </p>
        </div>

        <div className="divide-y divide-border rounded-md border border-border">
          <label className="flex cursor-pointer items-center justify-between px-4 py-3 text-xs">
            <div>
              <p className="font-medium">Human-Verified Prompt Enhancement</p>
              <p className="text-muted-foreground">
                Show an editable enhanced prompt preview before sending to the model.
              </p>
            </div>
            <input
              type="checkbox"
              checked={settings.promptEnhancementEnabled}
              onChange={(e) =>
                onChange({ ...settings, promptEnhancementEnabled: e.target.checked })
              }
            />
          </label>

          <label className="flex cursor-pointer items-center justify-between px-4 py-3 text-xs">
            <div>
              <p className="font-medium">Task-Adaptive Parameters</p>
              <p className="text-muted-foreground">
                Automatically tune temperature, top_p, and max_tokens by task (Math, Code, Creative).
              </p>
            </div>
            <input
              type="checkbox"
              checked={settings.adaptiveEnabled}
              onChange={(e) => onChange({ ...settings, adaptiveEnabled: e.target.checked })}
            />
          </label>
        </div>

        <div className="space-y-4 rounded-md border border-border p-4 text-xs">
          <p className="font-medium">
            Manual Sampling Parameters{" "}
            {settings.adaptiveEnabled && (
              <span className="font-normal text-muted-foreground">
                (used when Adaptive Parameters is OFF)
              </span>
            )}
          </p>

          <label className="block space-y-1">
            <div className="flex justify-between">
              <span>Temperature</span>
              <span>{settings.temperature.toFixed(2)}</span>
            </div>
            <input
              type="range"
              min={0}
              max={1.5}
              step={0.05}
              disabled={settings.adaptiveEnabled}
              value={settings.temperature}
              onChange={(e) => onChange({ ...settings, temperature: Number(e.target.value) })}
              className="w-full"
            />
          </label>

          <label className="block space-y-1">
            <div className="flex justify-between">
              <span>Top P</span>
              <span>{settings.topP.toFixed(2)}</span>
            </div>
            <input
              type="range"
              min={0.1}
              max={1.0}
              step={0.05}
              disabled={settings.adaptiveEnabled}
              value={settings.topP}
              onChange={(e) => onChange({ ...settings, topP: Number(e.target.value) })}
              className="w-full"
            />
          </label>

          <label className="block space-y-1">
            <div className="flex justify-between">
              <span>Max Tokens</span>
              <span>{settings.maxTokens}</span>
            </div>
            <input
              type="range"
              min={128}
              max={2048}
              step={64}
              disabled={settings.adaptiveEnabled}
              value={settings.maxTokens}
              onChange={(e) => onChange({ ...settings, maxTokens: Number(e.target.value) })}
              className="w-full"
            />
          </label>
        </div>

        <div className="space-y-2 rounded-md border border-border p-4 text-xs">
          <div className="flex items-center justify-between">
            <div>
              <p className="font-medium">Diagnostics &amp; Support Bundle</p>
              <p className="text-muted-foreground">
                Exports hardware, model health, and recent logs. Chats and memories are excluded.
              </p>
            </div>
            <Button
              size="sm"
              variant="outline"
              onClick={() => {
                setDiagStatus("Exporting...");
                void taelIpc
                  .exportDiagnostics()
                  .then((path) => setDiagStatus(`Saved redacted bundle: ${path}`))
                  .catch((err) => setDiagStatus(`Export failed: ${String(err)}`));
              }}
            >
              <Download className="h-3.5 w-3.5" />
              Export Diagnostics
            </Button>
          </div>
          {diagStatus && <p className="text-[11px] text-muted-foreground">{diagStatus}</p>}
        </div>

        <div className="space-y-2 rounded-md border border-border p-4 text-xs">
          <div className="flex items-center justify-between">
            <div>
              <p className="font-medium">Offline SHA-256 Checksum Verifier</p>
              <p className="text-muted-foreground">
                Compute SHA-256 of any local `.gguf` model or installer without internet access.
              </p>
            </div>
            <div className="flex gap-2">
              {onOpenWizard && (
                <Button size="sm" variant="ghost" onClick={onOpenWizard}>
                  Setup Wizard
                </Button>
              )}
              <Button
                size="sm"
                variant="outline"
                onClick={() => {
                  void taelIpc.pickGgufFile().then((picked) => {
                    if (!picked) return;
                    setChecksumStatus("Computing SHA-256...");
                    void taelIpc
                      .verifyChecksum(picked)
                      .then((v) => setChecksumStatus(`SHA-256: ${v.sha256}`))
                      .catch((err) => setChecksumStatus(`Failed: ${String(err)}`));
                  });
                }}
              >
                Verify GGUF SHA-256
              </Button>
            </div>
          </div>
          {checksumStatus && (
            <p className="break-all font-mono text-[11px] text-muted-foreground">{checksumStatus}</p>
          )}
        </div>

        {onResetDefaults && (
          <div className="flex items-center justify-between rounded-md border border-border p-4 text-xs">
            <div>
              <p className="font-medium">Reset Settings to Defaults</p>
              <p className="text-muted-foreground">
                Restores adaptive parameters and memory privacy switches to `config/default.toml`.
              </p>
            </div>
            <Button size="sm" variant="outline" onClick={() => void onResetDefaults()}>
              <RotateCcw className="h-3.5 w-3.5" />
              Reset Defaults
            </Button>
          </div>
        )}

        {onWipeAllData && (
          <div className="flex items-center justify-between rounded-md border border-border p-4 text-xs">
            <div>
              <p className="font-medium">Wipe All Local Data</p>
              <p className="text-muted-foreground">
                Permanently deletes all local chats, memories, documents, and vector indexes.
              </p>
            </div>
            <Button
              size="sm"
              variant="outline"
              className="text-red-600 hover:bg-red-500/10"
              onClick={() => {
                if (
                  window.confirm(
                    "Permanently delete ALL local chats, memories, documents, and vectors? This cannot be undone."
                  )
                ) {
                  void onWipeAllData();
                }
              }}
            >
              <Trash2 className="h-3.5 w-3.5" />
              Wipe All Data
            </Button>
          </div>
        )}

        {tomlConfig && (
          <div className="space-y-2">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
              Active TOML Baseline (`config/default.toml`)
            </h3>
            <pre className="max-h-60 overflow-auto rounded-md border border-border bg-secondary/30 p-3 text-[11px]">
              {JSON.stringify(tomlConfig, null, 2)}
            </pre>
          </div>
        )}
      </div>
    </div>
  );
}
