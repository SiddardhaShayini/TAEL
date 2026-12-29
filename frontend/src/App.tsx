import { useCallback, useEffect, useRef, useState } from "react";
import { Activity, AlertTriangle, X } from "lucide-react";
import { AgentView } from "@/components/AgentView";
import { ChatView } from "@/components/ChatView";
import { DocumentsView } from "@/components/DocumentsView";
import { FirstRunWizard } from "@/components/FirstRunWizard";
import { GlobalSearchModal } from "@/components/GlobalSearchModal";
import { MemoryView } from "@/components/MemoryView";
import { ModelsView } from "@/components/ModelsSettingsView";
import { SettingsView } from "@/components/SettingsView";
import { Sidebar } from "@/components/Sidebar";
import {
  applyAppearanceToDocument,
  loadStoredAppearance,
  saveStoredAppearance,
} from "@/lib/appearance";
import { isTauriRuntime, taelIpc } from "@/lib/ipc";
import type {
  AdaptiveSettings,
  AppearanceSettings,
  ChatMessage,
  ChatSession,
  DocumentItem,
  HardwareSnapshot,
  LocalModelInfo,
  MemoryItem,
  MemorySettings,
  ModelHealth,
  ModelStatistics,
  PromptDraft,
  ViewTab,
} from "@/types/tael";

export default function App() {
  const [activeTab, setActiveTab] = useState<ViewTab>("chat");
  const [sessions, setSessions] = useState<ChatSession[]>([]);
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [streamingText, setStreamingText] = useState("");
  const [isGenerating, setIsGenerating] = useState(false);
  const [pendingDraft, setPendingDraft] = useState<PromptDraft | null>(null);
  const [useRag, setUseRag] = useState(false);
  const [focusedDocument, setFocusedDocument] = useState<{ id: string; name: string } | null>(null);

  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [memorySettings, setMemorySettings] = useState<MemorySettings>({
    remember_chats: true,
    remember_personal_info: false,
    remember_long_term: false,
  });
  const [memories, setMemories] = useState<MemoryItem[]>([]);
  const [models, setModels] = useState<LocalModelInfo[]>([]);
  const [modelHealth, setModelHealth] = useState<ModelHealth>({
    loaded: false,
    generating: false,
    model_path: null,
    model_name: null,
  });
  const [modelBusy, setModelBusy] = useState(false);
  const [lastStats, setLastStats] = useState<ModelStatistics | null>(null);
  const [hardware, setHardware] = useState<HardwareSnapshot | null>(null);
  const [appError, setAppError] = useState<string | null>(null);
  const [memoryNotice, setMemoryNotice] = useState<string | null>(null);
  const [searchOpen, setSearchOpen] = useState(false);
  const [wizardOpen, setWizardOpen] = useState(false);
  const [tomlConfig, setTomlConfig] = useState<Record<string, unknown> | null>(null);
  const [appearance, setAppearance] = useState<AppearanceSettings>(() => loadStoredAppearance());
  const [adaptiveSettings, setAdaptiveSettings] = useState<AdaptiveSettings>({
    adaptiveEnabled: true,
    promptEnhancementEnabled: true,
    temperature: 0.7,
    topP: 0.9,
    maxTokens: 1024,
  });

  const streamBufferRef = useRef("");
  const streamingSessionIdRef = useRef<string | null>(null);
  const sessionLoadSeqRef = useRef(0);
  const activeSessionRef = useRef<string | null>(null);
  activeSessionRef.current = activeSessionId;

  const handleUpdateAppearance = useCallback((next: AppearanceSettings) => {
    setAppearance(next);
    saveStoredAppearance(next);
    applyAppearanceToDocument(next);
    if (isTauriRuntime()) {
      void taelIpc.setSetting("ui.theme", next.theme);
      void taelIpc.setSetting("ui.font_size", next.fontSize);
      void taelIpc.setSetting("ui.font_family", next.fontFamily);
      void taelIpc.setSetting("ui.density", next.density);
      void taelIpc.setSetting("ui.sidebar_collapsed", String(next.sidebarCollapsed));
    }
  }, []);

  useEffect(() => {
    applyAppearanceToDocument(appearance);
    if (appearance.theme !== "system" || !window.matchMedia) return;
    const media = window.matchMedia("(prefers-color-scheme: dark)");
    const onSystemThemeChange = () => applyAppearanceToDocument(appearance);
    media.addEventListener("change", onSystemThemeChange);
    return () => media.removeEventListener("change", onSystemThemeChange);
  }, [appearance]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setSearchOpen((prev) => !prev);
      } else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "b") {
        e.preventDefault();
        setAppearance((prev) => {
          const next = { ...prev, sidebarCollapsed: !prev.sidebarCollapsed };
          saveStoredAppearance(next);
          if (isTauriRuntime()) {
            void taelIpc.setSetting("ui.sidebar_collapsed", String(next.sidebarCollapsed));
          }
          return next;
        });
      } else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "n") {
        e.preventDefault();
        handleNewChat();
      } else if (e.key === "Escape" && isGenerating) {
        void taelIpc.cancelGeneration().finally(() => setIsGenerating(false));
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [isGenerating]);

  const refreshWorkspace = useCallback(async () => {
    if (!isTauriRuntime()) return;
    const [sessList, docsList, memSet, memList, modelList, mHealth, allCfg, hw] =
      await Promise.allSettled([
        taelIpc.listSessions(),
        taelIpc.listDocuments(),
        taelIpc.getMemorySettings(),
        taelIpc.listMemories(),
        taelIpc.listModels(),
        taelIpc.getModelHealth(),
        taelIpc.getAllSettings(),
        taelIpc.getHardwareStatus(),
      ]);

    if (sessList.status === "fulfilled") setSessions(sessList.value);
    if (docsList.status === "fulfilled") setDocuments(docsList.value);
    if (memSet.status === "fulfilled") setMemorySettings(memSet.value);
    if (memList.status === "fulfilled") setMemories(memList.value);
    if (modelList.status === "fulfilled") setModels(modelList.value);
    if (mHealth.status === "fulfilled") setModelHealth(mHealth.value);
    if (allCfg.status === "fulfilled") {
      setTomlConfig(allCfg.value.config);
      const map = new Map(allCfg.value.settings.map((s) => [s.key, s.value]));
      setAdaptiveSettings((prev) => ({
        ...prev,
        adaptiveEnabled: map.get("ai.adaptive_enabled") !== "false",
        promptEnhancementEnabled: map.get("ai.prompt_enhancement_enabled") !== "false",
      }));
      const uiTheme = map.get("ui.theme");
      const uiFontSize = map.get("ui.font_size");
      const uiFontFamily = map.get("ui.font_family");
      const uiDensity = map.get("ui.density");
      const uiSidebar = map.get("ui.sidebar_collapsed");
      if (uiTheme || uiFontSize || uiFontFamily || uiDensity || uiSidebar) {
        setAppearance((prev) => {
          const merged: AppearanceSettings = {
            theme:
              uiTheme === "dark" || uiTheme === "light" || uiTheme === "system"
                ? uiTheme
                : prev.theme,
            fontSize:
              uiFontSize === "sm" || uiFontSize === "md" || uiFontSize === "lg"
                ? uiFontSize
                : prev.fontSize,
            fontFamily:
              uiFontFamily === "system" || uiFontFamily === "sans" || uiFontFamily === "mono"
                ? uiFontFamily
                : prev.fontFamily,
            density:
              uiDensity === "compact" || uiDensity === "comfortable" ? uiDensity : prev.density,
            sidebarCollapsed: uiSidebar ? uiSidebar === "true" : prev.sidebarCollapsed,
          };
          saveStoredAppearance(merged);
          applyAppearanceToDocument(merged);
          return merged;
        });
      }
      const onboardingDone = map.get("app.onboarding_done") === "true";
      const noModels = modelList.status === "fulfilled" && modelList.value.length === 0;
      const notLoaded = mHealth.status === "fulfilled" && !mHealth.value.loaded;
      if (!onboardingDone && noModels && notLoaded) {
        setWizardOpen(true);
      }
    }
    if (hw.status === "fulfilled") setHardware(hw.value.snapshot);
  }, []);

  useEffect(() => {
    void refreshWorkspace();
  }, [refreshWorkspace]);

  useEffect(() => {
    if (!isTauriRuntime()) return;
    let aborted = false;
    let rafPending = false;
    const unlisteners: Array<() => void> = [];

    void Promise.all([
      taelIpc.onToken((payload) => {
        streamBufferRef.current += payload.token;
        const targetSid = payload.session_id ?? streamingSessionIdRef.current;
        if (targetSid && targetSid !== activeSessionRef.current) {
          return;
        }
        if (!rafPending) {
          rafPending = true;
          requestAnimationFrame(() => {
            rafPending = false;
            setStreamingText(streamBufferRef.current);
          });
        }
      }),
      taelIpc.onDone((payload) => {
        const finalReply = streamBufferRef.current;
        const originSid = payload.session_id ?? streamingSessionIdRef.current;
        streamBufferRef.current = "";
        streamingSessionIdRef.current = null;
        setStreamingText("");
        setIsGenerating(false);
        if (payload.statistics) setLastStats(payload.statistics);
        if (finalReply) {
          if (!originSid || originSid === activeSessionRef.current) {
            setMessages((prev) => [...prev, { role: "assistant", content: finalReply }]);
          }
          if (originSid) {
            void taelIpc.addSessionMessage(originSid, "assistant", finalReply);
          }
        }
      }),
      taelIpc.onError((payload) => {
        const originSid = payload.session_id ?? streamingSessionIdRef.current;
        streamBufferRef.current = "";
        streamingSessionIdRef.current = null;
        setStreamingText("");
        setIsGenerating(false);
        if (!originSid || originSid === activeSessionRef.current) {
          setMessages((prev) => [...prev, { role: "assistant", content: `Error: ${payload.error}` }]);
        } else {
          setAppError(`Generation error: ${payload.error}`);
        }
      }),
      taelIpc.onHardware((snap) => setHardware(snap)),
      taelIpc.onWorkerCrashed(() => {
        setIsGenerating(false);
        setAppError("Local AI worker exited unexpectedly. Retry your request to respawn automatically.");
      }),
    ]).then((fns) => {
      if (aborted) {
        fns.forEach((fn) => fn());
      } else {
        unlisteners.push(...fns);
      }
    });

    return () => {
      aborted = true;
      unlisteners.forEach((fn) => fn());
    };
  }, []);

  const ensureActiveSession = async (firstTitle: string): Promise<string> => {
    if (activeSessionId) return activeSessionId;
    const created = await taelIpc.createSession(firstTitle.slice(0, 48) || "New Chat");
    setActiveSessionId(created.id);
    if (!created.ephemeral) {
      setSessions((prev) => [created, ...prev]);
    }
    return created.id;
  };

  const dispatchPrompt = async (finalPrompt: string, enhanced?: string) => {
    try {
      setAppError(null);
      const sid = isTauriRuntime() ? await ensureActiveSession(finalPrompt) : "preview";
      setMessages((prev) => [...prev, { role: "user", content: finalPrompt, enhanced_prompt: enhanced }]);
      if (isTauriRuntime()) {
        const addRes = await taelIpc.addSessionMessage(sid, "user", finalPrompt, enhanced);
        if (addRes.extracted_memories.length > 0) {
          setMemories(await taelIpc.listMemories());
          const count = addRes.extracted_memories.length;
          setMemoryNotice(`Saved ${count} ${count === 1 ? "memory" : "memories"} from your message.`);
        }
        streamBufferRef.current = "";
        streamingSessionIdRef.current = sid;
        setStreamingText("");
        setIsGenerating(true);
        await taelIpc.streamChat({
          prompt: finalPrompt,
          sessionId: sid,
          useRag,
          ragDocumentId: focusedDocument?.id ?? null,
          adaptiveEnabled: adaptiveSettings.adaptiveEnabled,
          temperature: adaptiveSettings.temperature,
          topP: adaptiveSettings.topP,
          maxTokens: adaptiveSettings.maxTokens,
        });
      }
    } catch (err) {
      setIsGenerating(false);
      setAppError(err instanceof Error ? err.message : String(err));
    }
  };

  const handleSubmitRawPrompt = async (raw: string) => {
    try {
      setAppError(null);
      if (!isTauriRuntime()) {
        await dispatchPrompt(raw);
        return;
      }
      if (adaptiveSettings.promptEnhancementEnabled) {
        const draft = await taelIpc.enhancePrompt(raw);
        setPendingDraft(draft);
      } else {
        await dispatchPrompt(raw);
      }
    } catch (err) {
      setAppError(err instanceof Error ? err.message : String(err));
    }
  };

  const handleResolveDraft = async (action: "approve" | "edit" | "skip", edited?: string) => {
    if (!pendingDraft) return;
    const draft = pendingDraft;
    setPendingDraft(null);
    const finalPrompt = await taelIpc.resolvePrompt(draft.draft_id, action, edited);
    await dispatchPrompt(finalPrompt, action === "skip" ? undefined : finalPrompt);
  };

  const handleNewChat = () => {
    setActiveSessionId(null);
    setMessages([]);
    setPendingDraft(null);
    setActiveTab("chat");
  };

  const handleSelectSession = async (sessionId: string) => {
    const seq = ++sessionLoadSeqRef.current;
    setActiveSessionId(sessionId);
    setStreamingText("");
    try {
      const loaded = await taelIpc.getSessionMessages(sessionId);
      if (sessionLoadSeqRef.current === seq) {
        setMessages(loaded);
      }
    } catch (err) {
      if (sessionLoadSeqRef.current === seq) {
        setAppError(err instanceof Error ? err.message : String(err));
      }
    }
  };

  const handleDeleteSession = async (sessionId: string) => {
    await taelIpc.deleteSession(sessionId);
    setSessions((prev) => prev.filter((s) => s.id !== sessionId));
    if (activeSessionId === sessionId) {
      handleNewChat();
    }
  };

  const handleRenameSession = async (sessionId: string, title: string) => {
    const updated = await taelIpc.renameSession(sessionId, title);
    if (updated) {
      setSessions((prev) => prev.map((s) => (s.id === sessionId ? updated : s)));
    }
  };

  const handleExportChat = async () => {
    if (!activeSessionId) return;
    const md = await taelIpc.exportSession(activeSessionId, "markdown");
    if (md && navigator.clipboard) {
      await navigator.clipboard.writeText(md);
      setMemoryNotice("Copied Markdown chat export to clipboard.");
    }
  };

  const handleRegenerateLast = async () => {
    if (isGenerating) return;
    const lastUser = [...messages].reverse().find((m) => m.role === "user");
    if (!lastUser) return;
    await dispatchPrompt(lastUser.content, lastUser.enhanced_prompt ?? undefined);
  };

  const handleResetDefaults = async () => {
    const res = await taelIpc.resetSettings();
    setMemorySettings(res.memory_settings);
    setAdaptiveSettings({
      adaptiveEnabled: true,
      promptEnhancementEnabled: true,
      temperature: 0.7,
      topP: 0.9,
      maxTokens: 1024,
    });
    setMemoryNotice("Settings reset to config/default.toml defaults.");
  };

  const handleWipeAllData = async () => {
    const wiped = await taelIpc.wipeAllData();
    if (wiped) {
      setSessions([]);
      setActiveSessionId(null);
      setMessages([]);
      setMemories([]);
      setDocuments([]);
      setFocusedDocument(null);
      setMemoryNotice("All local chats, memories, documents, and vectors have been wiped.");
    }
  };

  const handleLoadModel = async (filePath?: string) => {
    setModelBusy(true);
    setAppError(null);
    try {
      const h = await taelIpc.loadModel(filePath);
      setModelHealth(h);
      void taelIpc.listModels().then(setModels);
    } catch (err) {
      setAppError(err instanceof Error ? err.message : String(err));
    } finally {
      setModelBusy(false);
    }
  };

  const handleUploadFileInChat = async (): Promise<string | null> => {
    setAppError(null);
    try {
      const picked = await taelIpc.pickDocumentFile();
      if (!picked) return null;
      const ingested = await taelIpc.ingestDocument(picked);
      setDocuments(await taelIpc.listDocuments());
      setUseRag(true);
      setFocusedDocument({ id: ingested.document_id, name: ingested.filename });
      return ingested.filename;
    } catch (err) {
      setAppError(err instanceof Error ? err.message : String(err));
      return null;
    }
  };

  const handleUnloadModel = async () => {
    setModelBusy(true);
    try {
      const h = await taelIpc.unloadModel();
      setModelHealth(h);
    } finally {
      setModelBusy(false);
    }
  };

  const handleSaveMessageToMemory = async (
    category: MemoryItem["category"],
    content: string
  ) => {
    if (!isTauriRuntime()) return;
    const stored = await taelIpc.addMemory(category, content);
    if (stored) {
      setMemories(await taelIpc.listMemories());
      setMemoryNotice(`Saved message to '${category}' memory.`);
    } else {
      setAppError(`Enable the matching memory switch in the Memory tab before saving '${category}' memories.`);
    }
  };

  const handleUpdateAdaptive = (next: AdaptiveSettings) => {
    setAdaptiveSettings(next);
    if (isTauriRuntime()) {
      void taelIpc.setSetting("ai.adaptive_enabled", String(next.adaptiveEnabled));
      void taelIpc.setSetting("ai.prompt_enhancement_enabled", String(next.promptEnhancementEnabled));
    }
  };

  return (
    <div className="flex h-screen w-screen overflow-hidden bg-background text-foreground">
      <Sidebar
        activeTab={activeTab}
        onSelectTab={setActiveTab}
        sessions={sessions}
        activeSessionId={activeSessionId}
        onSelectSession={(sid) => void handleSelectSession(sid)}
        onNewChat={handleNewChat}
        onDeleteSession={(sid) => void handleDeleteSession(sid)}
        onRenameSession={(sid, title) => void handleRenameSession(sid, title)}
        onOpenSearch={() => setSearchOpen(true)}
        collapsed={appearance.sidebarCollapsed}
        onToggleCollapse={() =>
          handleUpdateAppearance({
            ...appearance,
            sidebarCollapsed: !appearance.sidebarCollapsed,
          })
        }
      />

      <GlobalSearchModal
        open={searchOpen}
        onClose={() => setSearchOpen(false)}
        onSelectSession={(sid) => {
          setActiveTab("chat");
          void handleSelectSession(sid);
        }}
        onSelectDocumentsTab={() => setActiveTab("documents")}
        onSelectMemoryTab={() => setActiveTab("memory")}
      />

      <FirstRunWizard
        open={wizardOpen}
        modelLoaded={modelHealth.loaded}
        memorySettings={memorySettings}
        onLoadModel={handleLoadModel}
        onUpdateMemorySettings={async (patch) => {
          const updated = await taelIpc.setMemorySettings(patch);
          setMemorySettings(updated);
        }}
        onComplete={() => {
          setWizardOpen(false);
          if (isTauriRuntime()) {
            void taelIpc.setSetting("app.onboarding_done", "true");
          }
        }}
      />

      <div className="flex flex-1 flex-col overflow-hidden">
        {hardware?.warning_message && (
          <div className="flex items-center gap-2 border-b border-border bg-secondary px-4 py-2 text-xs">
            <AlertTriangle className="h-4 w-4 shrink-0" />
            <span>{hardware.warning_message}</span>
          </div>
        )}

        {appError && (
          <div className="flex items-center justify-between gap-2 border-b border-border bg-secondary/70 px-4 py-2 text-xs">
            <span>{appError}</span>
            <button
              type="button"
              onClick={() => setAppError(null)}
              className="rounded p-0.5 hover:bg-secondary"
              title="Dismiss"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        )}

        {memoryNotice && (
          <div className="flex items-center justify-between gap-2 border-b border-border bg-secondary/40 px-4 py-1.5 text-xs text-muted-foreground">
            <span>{memoryNotice}</span>
            <button
              type="button"
              onClick={() => setMemoryNotice(null)}
              className="rounded p-0.5 hover:bg-secondary"
              title="Dismiss"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        )}

        <div className="flex-1 overflow-hidden">
          {activeTab === "chat" && (
            <ChatView
              messages={messages}
              streamingText={streamingText}
              isGenerating={isGenerating}
              modelHealth={modelHealth}
              promptEnhancementEnabled={adaptiveSettings.promptEnhancementEnabled}
              pendingDraft={pendingDraft}
              useRag={useRag}
              focusedDocument={focusedDocument}
              onToggleRag={setUseRag}
              onClearFocusedDocument={() => setFocusedDocument(null)}
              onUploadFileInChat={handleUploadFileInChat}
              onSubmitRawPrompt={(raw) => void handleSubmitRawPrompt(raw)}
              onResolveDraft={(action, edited) => void handleResolveDraft(action, edited)}
              onSaveToMemory={(cat, content) => void handleSaveMessageToMemory(cat, content)}
              onRegenerateLast={() => void handleRegenerateLast()}
              onExportChat={() => void handleExportChat()}
              onStopGeneration={() => {
                void taelIpc.cancelGeneration().finally(() => {
                  setIsGenerating(false);
                });
              }}
              onLoadDefaultModel={() => void handleLoadModel()}
            />
          )}

          {activeTab === "documents" && (
            <DocumentsView
              documents={documents}
              onIngestPath={async (path) => {
                await taelIpc.ingestDocument(path);
                setDocuments(await taelIpc.listDocuments());
              }}
              onDeleteDocument={async (docId) => {
                await taelIpc.deleteDocument(docId);
                setDocuments((prev) => prev.filter((d) => d.id !== docId));
              }}
              onSearchRag={(q) => taelIpc.searchRag(q)}
            />
          )}

          {activeTab === "memory" && (
            <MemoryView
              settings={memorySettings}
              memories={memories}
              onUpdateSettings={async (patch) => {
                const updated = await taelIpc.setMemorySettings(patch);
                setMemorySettings(updated);
                setMemories(await taelIpc.listMemories());
                setSessions(await taelIpc.listSessions());
              }}
              onAddMemory={async (cat, content) => {
                const stored = await taelIpc.addMemory(cat, content);
                if (stored) setMemories(await taelIpc.listMemories());
                return stored;
              }}
              onEditMemory={async (id, content) => {
                await taelIpc.updateMemory(id, content);
                setMemories(await taelIpc.listMemories());
              }}
              onDeleteMemory={async (id) => {
                await taelIpc.deleteMemory(id);
                setMemories((prev) => prev.filter((m) => m.id !== id));
              }}
            />
          )}

          {activeTab === "models" && (
            <ModelsView
              models={models}
              modelHealth={modelHealth}
              hardware={hardware}
              busy={modelBusy}
              onRefreshModels={() => void taelIpc.listModels().then(setModels)}
              onLoadModel={(path) => void handleLoadModel(path)}
              onUnloadModel={() => void handleUnloadModel()}
            />
          )}

          {activeTab === "agent" && <AgentView />}

          {activeTab === "settings" && (
            <SettingsView
              settings={adaptiveSettings}
              onChange={handleUpdateAdaptive}
              appearance={appearance}
              onChangeAppearance={handleUpdateAppearance}
              memorySettings={memorySettings}
              onUpdateMemorySettings={async (patch) => {
                const updated = await taelIpc.setMemorySettings(patch);
                setMemorySettings(updated);
                setMemories(await taelIpc.listMemories());
                setSessions(await taelIpc.listSessions());
              }}
              models={models}
              modelHealth={modelHealth}
              hardware={hardware}
              tomlConfig={tomlConfig}
              onPersistSetting={async (key, value) => {
                if (!isTauriRuntime()) return;
                await taelIpc.setSetting(key, value);
                const allCfg = await taelIpc.getAllSettings();
                setTomlConfig(allCfg.config);
              }}
              onNavigateTab={setActiveTab}
              onResetDefaults={handleResetDefaults}
              onWipeAllData={handleWipeAllData}
              onOpenWizard={() => setWizardOpen(true)}
            />
          )}
        </div>

        <footer className="flex items-center justify-between border-t border-border px-4 py-1.5 text-[11px] text-muted-foreground">
          <div className="flex items-center gap-2">
            <Activity className="h-3.5 w-3.5" />
            <span>
              {hardware
                ? `RAM: ${hardware.process_rss_mb.toFixed(0)} MB RSS (${hardware.available_ram_mb.toFixed(
                    0
                  )} MB free) • CPU: ${hardware.cpu_percent.toFixed(0)}% • Tier: ${hardware.tier}`
                : "Offline Local Workspace"}
            </span>
          </div>
          <div className="flex items-center gap-3">
            {lastStats && <span>{lastStats.tokens_per_second.toFixed(1)} tok/s</span>}
            <span>{modelHealth.loaded ? modelHealth.model_name : "Model unloaded"}</span>
          </div>
        </footer>
      </div>
    </div>
  );
}
