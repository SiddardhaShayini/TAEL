import { useState } from "react";
import {
  Activity,
  Brain,
  Cpu,
  Download,
  Info,
  Lock,
  Palette,
  RotateCcw,
  Sliders,
  Sparkles,
  Trash2,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { taelIpc } from "@/lib/ipc";
import { cn } from "@/lib/utils";
import type {
  AdaptiveSettings,
  AppearanceSettings,
  FontFamilyPreset,
  FontSizePreset,
  HardwareSnapshot,
  LocalModelInfo,
  MemorySettings,
  ModelHealth,
  ThemeMode,
  UiDensity,
  UpdateCheckResult,
  ViewTab,
} from "@/types/tael";

type SettingsSectionId =
  | "general"
  | "appearance"
  | "ai"
  | "memory"
  | "models"
  | "performance"
  | "privacy"
  | "about";

const SECTIONS: Array<{
  id: SettingsSectionId;
  label: string;
  icon: typeof Sliders;
}> = [
  { id: "general", label: "General", icon: Sliders },
  { id: "appearance", label: "Appearance", icon: Palette },
  { id: "ai", label: "AI", icon: Sparkles },
  { id: "memory", label: "Memory", icon: Brain },
  { id: "models", label: "Models", icon: Cpu },
  { id: "performance", label: "Performance", icon: Activity },
  { id: "privacy", label: "Privacy", icon: Lock },
  { id: "about", label: "About", icon: Info },
];

export interface SettingsViewProps {
  settings: AdaptiveSettings;
  onChange: (next: AdaptiveSettings) => void;
  appearance: AppearanceSettings;
  onChangeAppearance: (next: AppearanceSettings) => void;
  memorySettings: MemorySettings;
  onUpdateMemorySettings: (patch: Partial<MemorySettings>) => Promise<void>;
  models: LocalModelInfo[];
  modelHealth: ModelHealth;
  hardware: HardwareSnapshot | null;
  tomlConfig: Record<string, unknown> | null;
  onPersistSetting?: (key: string, value: string) => Promise<void>;
  onNavigateTab?: (tab: ViewTab) => void;
  onResetDefaults?: () => Promise<void>;
  onWipeAllData?: () => Promise<void>;
  onOpenWizard?: () => void;
}

export function SettingsView({
  settings,
  onChange,
  appearance,
  onChangeAppearance,
  memorySettings,
  onUpdateMemorySettings,
  models,
  modelHealth,
  hardware,
  tomlConfig,
  onPersistSetting,
  onNavigateTab,
  onResetDefaults,
  onWipeAllData,
  onOpenWizard,
}: SettingsViewProps) {
  const [section, setSection] = useState<SettingsSectionId>("general");
  const [diagStatus, setDiagStatus] = useState<string | null>(null);
  const [checksumStatus, setChecksumStatus] = useState<string | null>(null);
  const [updateResult, setUpdateResult] = useState<UpdateCheckResult | null>(null);
  const [checkingUpdate, setCheckingUpdate] = useState(false);

  const windowCfg = (tomlConfig?.window as Record<string, unknown> | undefined) ?? {};
  const appCfg = (tomlConfig?.app as Record<string, unknown> | undefined) ?? {};
  const modelCfg = (tomlConfig?.model as Record<string, unknown> | undefined) ?? {};

  const startMaximized = windowCfg.start_maximized !== false;
  const offlineOnly = appCfg.offline_only !== false;
  const language = typeof appCfg.language === "string" ? appCfg.language : "en";
  const contextLength = typeof modelCfg.context_length === "number" ? modelCfg.context_length : 4096;
  const threads = typeof modelCfg.threads === "number" ? modelCfg.threads : 4;

  return (
    <div className="flex h-full overflow-hidden">
      <aside className="w-48 shrink-0 border-r border-border bg-secondary/20 p-3">
        <h2 className="px-2 pb-2 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
          Settings
        </h2>
        <nav className="space-y-1">
          {SECTIONS.map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              type="button"
              onClick={() => setSection(id)}
              className={cn(
                "flex w-full items-center gap-2.5 rounded-md px-2.5 py-2 text-xs font-medium transition-colors",
                section === id
                  ? "bg-primary text-primary-foreground"
                  : "text-muted-foreground hover:bg-secondary hover:text-foreground"
              )}
            >
              <Icon className="h-3.5 w-3.5 shrink-0" />
              <span>{label}</span>
            </button>
          ))}
        </nav>
      </aside>

      <div className="flex-1 overflow-y-auto p-6">
        <div className="mx-auto max-w-2xl space-y-6 text-xs">
          {section === "general" && (
            <>
              <div>
                <h3 className="text-base font-semibold">General</h3>
                <p className="text-muted-foreground">
                  Startup behavior, language, onboarding, and configuration reset.
                </p>
              </div>

              <div className="divide-y divide-border rounded-md border border-border">
                <label className="flex cursor-pointer items-center justify-between px-4 py-3">
                  <div>
                    <p className="font-medium">Start Window Maximized</p>
                    <p className="text-muted-foreground">
                      Open TAEL maximized on launch (saved to config/user.toml).
                    </p>
                  </div>
                  <input
                    type="checkbox"
                    checked={startMaximized}
                    onChange={(e) =>
                      void onPersistSetting?.("window.start_maximized", String(e.target.checked))
                    }
                  />
                </label>

                <div className="flex items-center justify-between px-4 py-3">
                  <div>
                    <p className="font-medium">Language</p>
                    <p className="text-muted-foreground">Interface locale.</p>
                  </div>
                  <select
                    value={language}
                    onChange={(e) => void onPersistSetting?.("app.language", e.target.value)}
                    className="rounded-md border border-border bg-background px-2.5 py-1.5 text-xs"
                  >
                    <option value="en">English (en)</option>
                  </select>
                </div>
              </div>

              {onOpenWizard && (
                <div className="flex items-center justify-between rounded-md border border-border p-4">
                  <div>
                    <p className="font-medium">First-Run Setup Wizard</p>
                    <p className="text-muted-foreground">
                      Re-open model selection and privacy onboarding.
                    </p>
                  </div>
                  <Button size="sm" variant="outline" onClick={onOpenWizard}>
                    Open Wizard
                  </Button>
                </div>
              )}

              {onResetDefaults && (
                <div className="flex items-center justify-between rounded-md border border-border p-4">
                  <div>
                    <p className="font-medium">Reset Settings to Defaults</p>
                    <p className="text-muted-foreground">
                      Clears config/user.toml overrides and restores config/default.toml baseline.
                    </p>
                  </div>
                  <Button size="sm" variant="outline" onClick={() => void onResetDefaults()}>
                    <RotateCcw className="h-3.5 w-3.5" />
                    Reset Defaults
                  </Button>
                </div>
              )}
            </>
          )}

          {section === "appearance" && (
            <>
              <div>
                <h3 className="text-base font-semibold">Appearance</h3>
                <p className="text-muted-foreground">
                  Theme, typography, UI density, and sidebar layout preferences.
                </p>
              </div>

              <div className="space-y-4 rounded-md border border-border p-4">
                <div className="grid gap-3 sm:grid-cols-2">
                  <label className="block space-y-1">
                    <span className="text-muted-foreground">Theme</span>
                    <select
                      value={appearance.theme}
                      onChange={(e) =>
                        onChangeAppearance({ ...appearance, theme: e.target.value as ThemeMode })
                      }
                      className="w-full rounded-md border border-border bg-background px-2.5 py-1.5 text-xs"
                    >
                      <option value="system">System (Follow Windows)</option>
                      <option value="light">Light</option>
                      <option value="dark">Dark</option>
                    </select>
                  </label>

                  <label className="block space-y-1">
                    <span className="text-muted-foreground">Font Size</span>
                    <select
                      value={appearance.fontSize}
                      onChange={(e) =>
                        onChangeAppearance({
                          ...appearance,
                          fontSize: e.target.value as FontSizePreset,
                        })
                      }
                      className="w-full rounded-md border border-border bg-background px-2.5 py-1.5 text-xs"
                    >
                      <option value="sm">Small (13px)</option>
                      <option value="md">Medium (14px)</option>
                      <option value="lg">Large (16px)</option>
                    </select>
                  </label>

                  <label className="block space-y-1">
                    <span className="text-muted-foreground">Font Family</span>
                    <select
                      value={appearance.fontFamily}
                      onChange={(e) =>
                        onChangeAppearance({
                          ...appearance,
                          fontFamily: e.target.value as FontFamilyPreset,
                        })
                      }
                      className="w-full rounded-md border border-border bg-background px-2.5 py-1.5 text-xs"
                    >
                      <option value="system">System Default</option>
                      <option value="sans">Sans-Serif</option>
                      <option value="mono">Monospace</option>
                    </select>
                  </label>

                  <label className="block space-y-1">
                    <span className="text-muted-foreground">UI Density</span>
                    <select
                      value={appearance.density}
                      onChange={(e) =>
                        onChangeAppearance({ ...appearance, density: e.target.value as UiDensity })
                      }
                      className="w-full rounded-md border border-border bg-background px-2.5 py-1.5 text-xs"
                    >
                      <option value="comfortable">Comfortable</option>
                      <option value="compact">Compact</option>
                    </select>
                  </label>
                </div>

                <label className="flex cursor-pointer items-center justify-between pt-1">
                  <div>
                    <p className="font-medium">Collapse Sidebar by Default</p>
                    <p className="text-muted-foreground">
                      Start with the compact icon navigation rail (toggle anytime with Ctrl+B).
                    </p>
                  </div>
                  <input
                    type="checkbox"
                    checked={appearance.sidebarCollapsed}
                    onChange={(e) =>
                      onChangeAppearance({ ...appearance, sidebarCollapsed: e.target.checked })
                    }
                  />
                </label>
              </div>
            </>
          )}

          {section === "ai" && (
            <>
              <div>
                <h3 className="text-base font-semibold">AI</h3>
                <p className="text-muted-foreground">
                  Prompt enhancement, task-adaptive tuning, and manual sampling defaults.
                </p>
              </div>

              <div className="divide-y divide-border rounded-md border border-border">
                <label className="flex cursor-pointer items-center justify-between px-4 py-3">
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

                <label className="flex cursor-pointer items-center justify-between px-4 py-3">
                  <div>
                    <p className="font-medium">Task-Adaptive Parameters</p>
                    <p className="text-muted-foreground">
                      Automatically tune temperature, top_p, and max_tokens by task.
                    </p>
                  </div>
                  <input
                    type="checkbox"
                    checked={settings.adaptiveEnabled}
                    onChange={(e) => onChange({ ...settings, adaptiveEnabled: e.target.checked })}
                  />
                </label>
              </div>

              <div className="space-y-4 rounded-md border border-border p-4">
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
            </>
          )}

          {section === "memory" && (
            <>
              <div className="flex items-center justify-between">
                <div>
                  <h3 className="text-base font-semibold">Memory</h3>
                  <p className="text-muted-foreground">
                    Three-switch privacy controls for local conversation and user memory.
                  </p>
                </div>
                {onNavigateTab && (
                  <Button size="sm" variant="outline" onClick={() => onNavigateTab("memory")}>
                    Manage Memories
                  </Button>
                )}
              </div>

              <div className="divide-y divide-border rounded-md border border-border">
                <label className="flex cursor-pointer items-center justify-between px-4 py-3">
                  <div>
                    <p className="font-medium">Remember Chats</p>
                    <p className="text-muted-foreground">
                      Persist conversation history locally in SQLite.
                    </p>
                  </div>
                  <input
                    type="checkbox"
                    checked={memorySettings.remember_chats}
                    onChange={(e) =>
                      void onUpdateMemorySettings({ remember_chats: e.target.checked })
                    }
                  />
                </label>

                <label className="flex cursor-pointer items-center justify-between px-4 py-3">
                  <div>
                    <p className="font-medium">Remember Personal Information</p>
                    <p className="text-muted-foreground">
                      Allow storing explicit profile facts you choose to save.
                    </p>
                  </div>
                  <input
                    type="checkbox"
                    checked={memorySettings.remember_personal_info}
                    onChange={(e) =>
                      void onUpdateMemorySettings({ remember_personal_info: e.target.checked })
                    }
                  />
                </label>

                <label className="flex cursor-pointer items-center justify-between px-4 py-3">
                  <div>
                    <p className="font-medium">Remember Long-Term Memories</p>
                    <p className="text-muted-foreground">
                      Allow cross-session semantic memory recall via sqlite-vec.
                    </p>
                  </div>
                  <input
                    type="checkbox"
                    checked={memorySettings.remember_long_term}
                    onChange={(e) =>
                      void onUpdateMemorySettings({ remember_long_term: e.target.checked })
                    }
                  />
                </label>
              </div>
            </>
          )}

          {section === "models" && (
            <>
              <div className="flex items-center justify-between">
                <div>
                  <h3 className="text-base font-semibold">Models</h3>
                  <p className="text-muted-foreground">
                    Installed GGUF models and active runtime selection.
                  </p>
                </div>
                {onNavigateTab && (
                  <Button size="sm" variant="outline" onClick={() => onNavigateTab("models")}>
                    Open Models Manager
                  </Button>
                )}
              </div>

              <div className="space-y-2 rounded-md border border-border p-4">
                <p className="font-medium">
                  Active Model: {modelHealth.loaded ? modelHealth.model_name : "None loaded"}
                </p>
                <p className="text-muted-foreground">
                  Discovered local GGUF files: {models.length}
                </p>
                <p className="text-muted-foreground">
                  Default baseline: {String(modelCfg.default_file ?? "Ministral-3-3B-Instruct-2512-Q4_K_M.gguf")}
                </p>
              </div>
            </>
          )}

          {section === "performance" && (
            <>
              <div>
                <h3 className="text-base font-semibold">Performance</h3>
                <p className="text-muted-foreground">
                  Hardware-aware telemetry and CPU/RAM ceilings for 8 GB RAM systems.
                </p>
              </div>

              <div className="grid gap-3 sm:grid-cols-3">
                <div className="rounded-md border border-border p-3">
                  <p className="text-muted-foreground">Process RSS</p>
                  <p className="mt-1 text-sm font-semibold">
                    {hardware ? `${hardware.process_rss_mb.toFixed(0)} MB` : "—"}
                  </p>
                </div>
                <div className="rounded-md border border-border p-3">
                  <p className="text-muted-foreground">Available RAM</p>
                  <p className="mt-1 text-sm font-semibold">
                    {hardware ? `${hardware.available_ram_mb.toFixed(0)} MB` : "—"}
                  </p>
                </div>
                <div className="rounded-md border border-border p-3">
                  <p className="text-muted-foreground">CPU / Tier</p>
                  <p className="mt-1 text-sm font-semibold">
                    {hardware ? `${hardware.cpu_percent.toFixed(0)}% • ${hardware.tier}` : "—"}
                  </p>
                </div>
              </div>

              <div className="divide-y divide-border rounded-md border border-border">
                <div className="flex items-center justify-between px-4 py-3">
                  <div>
                    <p className="font-medium">Default Context Length</p>
                    <p className="text-muted-foreground">
                      Automatically throttled to 2048/1024 when free RAM drops.
                    </p>
                  </div>
                  <select
                    value={contextLength}
                    onChange={(e) =>
                      void onPersistSetting?.("model.context_length", e.target.value)
                    }
                    className="rounded-md border border-border bg-background px-2.5 py-1.5 text-xs"
                  >
                    <option value={2048}>2048 tokens</option>
                    <option value={4096}>4096 tokens</option>
                  </select>
                </div>

                <div className="flex items-center justify-between px-4 py-3">
                  <div>
                    <p className="font-medium">CPU Inference Threads</p>
                    <p className="text-muted-foreground">Recommended 4 for Intel i5.</p>
                  </div>
                  <select
                    value={threads}
                    onChange={(e) => void onPersistSetting?.("model.threads", e.target.value)}
                    className="rounded-md border border-border bg-background px-2.5 py-1.5 text-xs"
                  >
                    <option value={2}>2 threads</option>
                    <option value={4}>4 threads</option>
                    <option value={6}>6 threads</option>
                  </select>
                </div>
              </div>
            </>
          )}

          {section === "privacy" && (
            <>
              <div>
                <h3 className="text-base font-semibold">Privacy &amp; Security</h3>
                <p className="text-muted-foreground">
                  Offline enforcement, diagnostics export, checksum verification, and data wipe.
                </p>
              </div>

              <div className="rounded-md border border-border">
                <label className="flex cursor-pointer items-center justify-between px-4 py-3">
                  <div>
                    <p className="font-medium">Offline-Only Mode</p>
                    <p className="text-muted-foreground">
                      Hard-blocks outbound network tools and automatic update checks.
                    </p>
                  </div>
                  <input
                    type="checkbox"
                    checked={offlineOnly}
                    onChange={(e) =>
                      void onPersistSetting?.("app.offline_only", String(e.target.checked))
                    }
                  />
                </label>
              </div>

              <div className="space-y-2 rounded-md border border-border p-4">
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

              <div className="space-y-2 rounded-md border border-border p-4">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="font-medium">Offline SHA-256 Checksum Verifier</p>
                    <p className="text-muted-foreground">
                      Compute SHA-256 of any local `.gguf` model or installer offline.
                    </p>
                  </div>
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
                {checksumStatus && (
                  <p className="break-all font-mono text-[11px] text-muted-foreground">
                    {checksumStatus}
                  </p>
                )}
              </div>

              {onWipeAllData && (
                <div className="flex items-center justify-between rounded-md border border-border p-4">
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
            </>
          )}

          {section === "about" && (
            <>
              <div>
                <h3 className="text-base font-semibold">About TAEL</h3>
                <p className="text-muted-foreground">
                  Task-Adaptive Efficient Language AI — Local-First Desktop Platform.
                </p>
              </div>

              <div className="divide-y divide-border rounded-md border border-border">
                <div className="flex justify-between px-4 py-2.5">
                  <span className="text-muted-foreground">Application Version</span>
                  <span className="font-medium">{String(appCfg.version ?? "6.0.0")}</span>
                </div>
                <div className="flex justify-between px-4 py-2.5">
                  <span className="text-muted-foreground">Desktop Runtime</span>
                  <span className="font-medium">Tauri v2 + Rust + React 18</span>
                </div>
                <div className="flex justify-between px-4 py-2.5">
                  <span className="text-muted-foreground">AI &amp; Storage</span>
                  <span className="font-medium">llama.cpp • SQLite + sqlite-vec • PyMuPDF</span>
                </div>
                <div className="flex justify-between px-4 py-2.5">
                  <span className="text-muted-foreground">License</span>
                  <span className="font-medium">Apache License 2.0 (see docs/LICENSE_AUDIT.md)</span>
                </div>
              </div>

              <div className="space-y-2 rounded-md border border-border p-4">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="font-medium">Software Updates</p>
                    <p className="text-muted-foreground">
                      Checks signed release manifest when Offline-Only Mode is disabled.
                    </p>
                  </div>
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={checkingUpdate}
                    onClick={() => {
                      setCheckingUpdate(true);
                      void taelIpc
                        .checkForUpdates()
                        .then(setUpdateResult)
                        .catch((err) =>
                          setUpdateResult({
                            status: "error",
                            current_version: String(appCfg.version ?? "6.0.0"),
                            update_available: false,
                            message: String(err),
                          })
                        )
                        .finally(() => setCheckingUpdate(false));
                    }}
                  >
                    {checkingUpdate ? "Checking..." : "Check for Updates"}
                  </Button>
                </div>
                {updateResult && (
                  <div className="space-y-1 rounded border border-border bg-secondary/20 p-2.5 text-[11px]">
                    <p className="font-medium">{updateResult.message}</p>
                    {updateResult.manifest?.release_notes && (
                      <p className="whitespace-pre-wrap text-muted-foreground">
                        {updateResult.manifest.release_notes}
                      </p>
                    )}
                  </div>
                )}
              </div>

              {tomlConfig && (
                <div className="space-y-2">
                  <h4 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                    Effective Merged Configuration (default.toml + user.toml)
                  </h4>
                  <pre className="max-h-60 overflow-auto rounded-md border border-border bg-secondary/30 p-3 text-[11px]">
                    {JSON.stringify(tomlConfig, null, 2)}
                  </pre>
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
