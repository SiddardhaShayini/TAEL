import { useState } from "react";
import { Check, Cpu, FolderOpen, ShieldCheck, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { taelIpc } from "@/lib/ipc";
import type { MemorySettings } from "@/types/tael";

interface FirstRunWizardProps {
  open: boolean;
  modelLoaded: boolean;
  memorySettings: MemorySettings;
  onLoadModel: (filePath?: string) => Promise<void>;
  onUpdateMemorySettings: (patch: Partial<MemorySettings>) => Promise<void>;
  onComplete: () => void;
}

export function FirstRunWizard({
  open,
  modelLoaded,
  memorySettings,
  onLoadModel,
  onUpdateMemorySettings,
  onComplete,
}: FirstRunWizardProps) {
  const [busy, setBusy] = useState(false);

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-background/80 p-4 backdrop-blur-sm">
      <div className="w-full max-w-lg space-y-5 rounded-lg border border-border bg-background p-6 shadow-lg">
        <div className="flex items-start justify-between">
          <div>
            <h2 className="text-base font-semibold">Welcome to TAEL</h2>
            <p className="text-xs text-muted-foreground">
              100% local, offline-first AI assistant optimized for 8 GB RAM laptops.
            </p>
          </div>
          <button type="button" onClick={onComplete} className="rounded p-1 hover:bg-secondary">
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="space-y-2 rounded-md border border-border p-3.5 text-xs">
          <div className="flex items-center justify-between">
            <span className="flex items-center gap-1.5 font-medium">
              <Cpu className="h-4 w-4" />
              1. Local GGUF Model
            </span>
            <span className="text-muted-foreground">{modelLoaded ? "Loaded" : "Not loaded"}</span>
          </div>
          <p className="text-muted-foreground">
            Select a quantized `.gguf` model (recommended: `Ministral-3-3B-Instruct-2512-Q4_K_M.gguf`).
          </p>
          <div className="flex gap-2">
            <Button
              size="sm"
              variant="outline"
              disabled={busy}
              onClick={() => {
                void taelIpc.pickGgufFile().then((picked) => {
                  if (!picked) return;
                  setBusy(true);
                  void onLoadModel(picked).finally(() => setBusy(false));
                });
              }}
            >
              <FolderOpen className="h-3.5 w-3.5" />
              Browse GGUF...
            </Button>
          </div>
        </div>

        <div className="space-y-2 rounded-md border border-border p-3.5 text-xs">
          <p className="flex items-center gap-1.5 font-medium">
            <ShieldCheck className="h-4 w-4" />
            2. Memory Privacy Defaults
          </p>
          <label className="flex cursor-pointer items-center justify-between">
            <span>Remember Chats (local SQLite)</span>
            <input
              type="checkbox"
              checked={memorySettings.remember_chats}
              onChange={(e) => void onUpdateMemorySettings({ remember_chats: e.target.checked })}
            />
          </label>
          <label className="flex cursor-pointer items-center justify-between">
            <span>Remember Personal Info</span>
            <input
              type="checkbox"
              checked={memorySettings.remember_personal_info}
              onChange={(e) =>
                void onUpdateMemorySettings({ remember_personal_info: e.target.checked })
              }
            />
          </label>
          <label className="flex cursor-pointer items-center justify-between">
            <span>Remember Long-Term Preferences</span>
            <input
              type="checkbox"
              checked={memorySettings.remember_long_term}
              onChange={(e) =>
                void onUpdateMemorySettings({ remember_long_term: e.target.checked })
              }
            />
          </label>
        </div>

        <div className="flex justify-end">
          <Button size="sm" onClick={onComplete}>
            <Check className="h-3.5 w-3.5" />
            Finish Setup
          </Button>
        </div>
      </div>
    </div>
  );
}
