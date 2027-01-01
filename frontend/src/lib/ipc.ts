import { invoke } from "@tauri-apps/api/core";
import { listen, type UnlistenFn } from "@tauri-apps/api/event";
import type {
  AgentPermissionChoice,
  AgentPermissionRequest,
  AgentPlanStep,
  AgentRunStatus,
  AuditLogEntry,
  ChatMessage,
  ChatSession,
  DocumentItem,
  GgufMetadata,
  GlobalSearchResult,
  HardwareSnapshot,
  LocalModelInfo,
  MemoryItem,
  MemorySettings,
  ModelHealth,
  ModelInspectResult,
  ModelStatistics,
  ProgressEvent,
  PromptDraft,
  RagHit,
  ToolManifest,
  UpdateCheckResult,
} from "@/types/tael";

export function isTauriRuntime(): boolean {
  return typeof window !== "undefined" && "__TAURI_INTERNALS__" in window;
}

async function safeInvoke<T>(cmd: string, args?: Record<string, unknown>): Promise<T> {
  if (!isTauriRuntime()) {
    throw new Error("Tauri desktop runtime is not active in browser preview.");
  }
  return invoke<T>(cmd, args);
}

export const taelIpc = {
  // Sessions
  listSessions: async (): Promise<ChatSession[]> => {
    const res = await safeInvoke<{ sessions: ChatSession[] }>("session_list");
    return res.sessions ?? [];
  },
  createSession: async (title = "New Chat", modelId?: string): Promise<ChatSession> => {
    const res = await safeInvoke<{ session: ChatSession }>("session_create", {
      title,
      modelId: modelId ?? null,
    });
    return res.session;
  },
  getSessionMessages: async (sessionId: string): Promise<ChatMessage[]> => {
    const res = await safeInvoke<{ messages: ChatMessage[] }>("session_messages", {
      sessionId,
    });
    return res.messages ?? [];
  },
  addSessionMessage: async (
    sessionId: string,
    role: ChatMessage["role"],
    content: string,
    enhancedPrompt?: string
  ): Promise<{ message: ChatMessage; extracted_memories: MemoryItem[] }> => {
    const res = await safeInvoke<{ message: ChatMessage; extracted_memories?: MemoryItem[] }>(
      "session_add_message",
      {
        sessionId,
        role,
        content,
        enhancedPrompt: enhancedPrompt ?? null,
      }
    );
    return {
      message: res.message,
      extracted_memories: res.extracted_memories ?? [],
    };
  },
  deleteSession: async (sessionId: string): Promise<void> => {
    await safeInvoke("session_delete", { sessionId });
  },
  renameSession: async (sessionId: string, title: string): Promise<ChatSession | null> => {
    const res = await safeInvoke<{ session: ChatSession | null }>("session_rename", {
      sessionId,
      title,
    });
    return res.session ?? null;
  },
  exportSession: async (
    sessionId: string,
    format: "markdown" | "json" = "markdown"
  ): Promise<string> => {
    const res = await safeInvoke<{ content: string }>("session_export", {
      sessionId,
      format,
    });
    return res.content ?? "";
  },

  // Prompt Enhancement & Model Inference
  enhancePrompt: async (prompt: string): Promise<PromptDraft> => {
    const res = await safeInvoke<{ draft: PromptDraft }>("ai_enhance_prompt", {
      prompt,
      useModel: false,
    });
    return res.draft;
  },
  resolvePrompt: async (
    draftId: string,
    action: "approve" | "edit" | "skip",
    editedPrompt?: string
  ): Promise<string> => {
    const res = await safeInvoke<{ final_prompt: string }>("ai_resolve_prompt", {
      draftId,
      action,
      editedPrompt: editedPrompt ?? null,
    });
    return res.final_prompt;
  },
  streamChat: async (params: {
    prompt: string;
    sessionId?: string;
    useRag?: boolean;
    ragDocumentId?: string | null;
    adaptiveEnabled?: boolean;
    temperature?: number;
    topP?: number;
    maxTokens?: number;
  }): Promise<string> => {
    return safeInvoke<string>("model_stream", {
      prompt: params.prompt,
      sessionId: params.sessionId ?? null,
      useContextBuilder: true,
      useRag: params.useRag ?? false,
      ragDocumentId: params.ragDocumentId ?? null,
      adaptiveEnabled: params.adaptiveEnabled ?? true,
      temperature: params.temperature ?? null,
      topP: params.topP ?? null,
      maxTokens: params.maxTokens ?? null,
    });
  },
  cancelGeneration: async (): Promise<void> => {
    await safeInvoke("model_cancel");
  },

  // Models
  listModels: async (): Promise<LocalModelInfo[]> => {
    return safeInvoke<LocalModelInfo[]>("model_list");
  },
  inspectModel: async (modelPath?: string): Promise<GgufMetadata> => {
    const res = await safeInvoke<{ metadata: GgufMetadata }>("model_inspect", {
      modelPath: modelPath ?? null,
    });
    return res.metadata;
  },
  inspectModelWithCompatibility: async (modelPath?: string): Promise<ModelInspectResult> => {
    return safeInvoke<ModelInspectResult>("model_inspect", {
      modelPath: modelPath ?? null,
    });
  },
  loadModel: async (modelPath?: string): Promise<ModelHealth> => {
    const res = await safeInvoke<{ health: ModelHealth }>("model_load", {
      modelPath: modelPath ?? null,
    });
    return res.health;
  },
  unloadModel: async (): Promise<ModelHealth> => {
    const res = await safeInvoke<{ health: ModelHealth }>("model_unload");
    return res.health;
  },
  getModelHealth: async (): Promise<ModelHealth> => {
    const res = await safeInvoke<{ health: ModelHealth }>("model_health");
    return res.health;
  },
  pickGgufFile: async (): Promise<string | null> => {
    return safeInvoke<string | null>("pick_gguf_file");
  },
  getModelsDir: async (): Promise<string> => {
    return safeInvoke<string>("get_models_dir");
  },
  openModelsFolder: async (): Promise<string> => {
    return safeInvoke<string>("open_models_folder");
  },

  // Memory
  getMemorySettings: async (): Promise<MemorySettings> => {
    const res = await safeInvoke<{ settings: MemorySettings }>("memory_get_settings");
    return res.settings;
  },
  setMemorySettings: async (settings: Partial<MemorySettings>): Promise<MemorySettings> => {
    const res = await safeInvoke<{ settings: MemorySettings }>("memory_set_settings", {
      rememberChats: settings.remember_chats ?? null,
      rememberPersonalInfo: settings.remember_personal_info ?? null,
      rememberLongTerm: settings.remember_long_term ?? null,
    });
    return res.settings;
  },
  listMemories: async (): Promise<MemoryItem[]> => {
    const res = await safeInvoke<{ memories: MemoryItem[] }>("memory_list", {
      category: null,
    });
    return res.memories ?? [];
  },
  addMemory: async (category: MemoryItem["category"], content: string): Promise<boolean> => {
    const res = await safeInvoke<{ stored: boolean }>("memory_add", {
      category,
      content,
      sessionId: null,
    });
    return Boolean(res.stored);
  },
  updateMemory: async (memoryId: string, content: string): Promise<void> => {
    await safeInvoke("memory_update", { memoryId, content, category: null });
  },
  deleteMemory: async (memoryId: string): Promise<void> => {
    await safeInvoke("memory_delete", { memoryId });
  },

  // Documents & RAG
  listDocuments: async (): Promise<DocumentItem[]> => {
    const res = await safeInvoke<{ documents: DocumentItem[] }>("rag_list_documents");
    return res.documents ?? [];
  },
  ingestDocument: async (
    filePath: string
  ): Promise<{ document_id: string; filename: string }> => {
    const res = await safeInvoke<{ document: { document_id: string; filename: string } }>(
      "rag_ingest",
      { filePath }
    );
    return res.document;
  },
  deleteDocument: async (documentId: string): Promise<void> => {
    await safeInvoke("rag_delete_document", { documentId });
  },
  searchRag: async (query: string, topK = 4): Promise<RagHit[]> => {
    const res = await safeInvoke<{ hits: RagHit[] }>("rag_search", { query, topK });
    return res.hits ?? [];
  },
  globalSearch: async (
    query: string,
    scope: "all" | "documents" | "chats" | "memories" = "all",
    limit = 12
  ): Promise<GlobalSearchResult[]> => {
    const res = await safeInvoke<{ results: GlobalSearchResult[] }>("global_search", {
      query,
      scope,
      limit,
    });
    return res.results ?? [];
  },
  pickDocumentFile: async (): Promise<string | null> => {
    return safeInvoke<string | null>("pick_document_file");
  },

  // Settings & Hardware
  getAllSettings: async (): Promise<{
    settings: Array<{ key: string; value: string }>;
    config: Record<string, unknown>;
  }> => {
    return safeInvoke("settings_get_all");
  },
  setSetting: async (key: string, value: string): Promise<void> => {
    await safeInvoke("settings_set", { key, value });
  },
  resetSettings: async (): Promise<{ memory_settings: MemorySettings }> => {
    return safeInvoke("settings_reset");
  },
  wipeAllData: async (): Promise<boolean> => {
    const res = await safeInvoke<{ wiped: boolean }>("data_wipe_all", { confirm: true });
    return Boolean(res.wiped);
  },
  getHardwareStatus: async (): Promise<{ snapshot: HardwareSnapshot }> => {
    return safeInvoke("hardware_status");
  },
  exportDiagnostics: async (): Promise<string> => {
    const res = await safeInvoke<{ path: string }>("export_diagnostics");
    return res.path;
  },
  verifyChecksum: async (
    filePath: string,
    expectedSha256?: string
  ): Promise<{ sha256: string; matched: boolean }> => {
    const res = await safeInvoke<{
      verification: { sha256: string; matched: boolean };
    }>("verify_checksum", {
      filePath,
      expectedSha256: expectedSha256 ?? null,
    });
    return res.verification;
  },
  checkForUpdates: async (manifestUrl?: string): Promise<UpdateCheckResult> => {
    const res = await safeInvoke<{ result: UpdateCheckResult }>("updater_check", {
      manifestUrl: manifestUrl ?? null,
    });
    return res.result;
  },

  // Agent (v6.1)
  agentPlan: async (params: {
    goal: string;
    workspace?: string;
    useRag?: boolean;
    sessionId?: string;
  }): Promise<AgentRunStatus> => {
    const res = await safeInvoke<{ agent: AgentRunStatus }>("agent_plan", {
      goal: params.goal,
      workspace: params.workspace ?? null,
      useRag: params.useRag ?? false,
      sessionId: params.sessionId ?? null,
    });
    return res.agent;
  },
  agentApprove: async (
    runId: string,
    interactivePermissions = true
  ): Promise<Record<string, unknown>> => {
    const res = await safeInvoke<{ result: Record<string, unknown> }>("agent_approve", {
      runId,
      interactivePermissions,
    });
    return res.result;
  },
  agentListRuns: async (limit = 50): Promise<Array<Record<string, unknown>>> => {
    const res = await safeInvoke<{ runs: Array<Record<string, unknown>> }>("agent_list_runs", {
      limit,
    });
    return res.runs ?? [];
  },
  agentGetRun: async (runId: string): Promise<Record<string, unknown> | null> => {
    const res = await safeInvoke<{ run?: Record<string, unknown> }>("agent_get_run", { runId });
    return res.run ?? null;
  },
  agentDeleteRun: async (runId: string): Promise<boolean> => {
    const res = await safeInvoke<{ deleted: boolean }>("agent_delete_run", { runId });
    return Boolean(res.deleted);
  },
  agentPermissionRespond: async (
    runId: string,
    decision: AgentPermissionChoice
  ): Promise<Record<string, unknown>> => {
    const res = await safeInvoke<{ result: Record<string, unknown> }>(
      "agent_permission_respond",
      { runId, decision }
    );
    return res.result;
  },
  pickWorkspaceFolder: async (): Promise<string | null> => {
    return safeInvoke<string | null>("pick_workspace_folder");
  },
  listAuditLog: async (limit = 50): Promise<AuditLogEntry[]> => {
    const res = await safeInvoke<{ entries?: AuditLogEntry[]; audit?: AuditLogEntry[] }>(
      "audit_list",
      { limit }
    );
    return res.entries ?? res.audit ?? [];
  },
  exportAuditLog: async (
    format: "json" | "csv" | "markdown" = "json",
    limit = 200
  ): Promise<{ format: string; content: string }> => {
    return safeInvoke<{ format: string; content: string }>("audit_export", { format, limit });
  },
  agentRegenerate: async (runId: string): Promise<AgentRunStatus> => {
    const res = await safeInvoke<{ agent: AgentRunStatus }>("agent_regenerate", { runId });
    return res.agent;
  },
  agentCancel: async (runId: string): Promise<AgentRunStatus> => {
    const res = await safeInvoke<{ agent: AgentRunStatus }>("agent_cancel", { runId });
    return res.agent;
  },
  agentStatus: async (runId: string): Promise<AgentRunStatus> => {
    const res = await safeInvoke<{ agent: AgentRunStatus }>("agent_status", { runId });
    return res.agent;
  },
  agentListTools: async (): Promise<ToolManifest[]> => {
    const res = await safeInvoke<{ tools: ToolManifest[] }>("agent_list_tools");
    return res.tools ?? [];
  },

  // Event Listeners
  onToken: (cb: (payload: { token: string; session_id?: string | null }) => void): Promise<UnlistenFn> =>
    listen<{ token: string; session_id?: string | null }>("llm://token", (e) => cb(e.payload)),
  onDone: (
    cb: (payload: { statistics?: ModelStatistics; session_id?: string | null }) => void
  ): Promise<UnlistenFn> =>
    listen<{ statistics?: ModelStatistics; session_id?: string | null }>("llm://done", (e) =>
      cb(e.payload)
    ),
  onError: (cb: (payload: { error: string; session_id?: string | null }) => void): Promise<UnlistenFn> =>
    listen<{ error: string; session_id?: string | null }>("llm://error", (e) => cb(e.payload)),
  onProgress: (cb: (payload: ProgressEvent) => void): Promise<UnlistenFn> =>
    listen<ProgressEvent>("tael://progress", (e) => cb(e.payload)),
  onHardware: (cb: (snapshot: HardwareSnapshot) => void): Promise<UnlistenFn> =>
    listen<{ snapshot: HardwareSnapshot }>("hardware://telemetry", (e) => cb(e.payload.snapshot)),
  onWorkerCrashed: (cb: () => void): Promise<UnlistenFn> =>
    listen("worker://crashed", () => cb()),
  onAgentState: (cb: (payload: { context: Record<string, unknown> }) => void): Promise<UnlistenFn> =>
    listen<{ context: Record<string, unknown> }>("agent://state", (e) => cb(e.payload)),
  onAgentStep: (
    cb: (payload: { run_id: string; step: AgentPlanStep }) => void
  ): Promise<UnlistenFn> =>
    listen<{ run_id: string; step: AgentPlanStep }>("agent://step", (e) => cb(e.payload)),
  onAgentPermissionRequest: (cb: (payload: AgentPermissionRequest) => void): Promise<UnlistenFn> =>
    listen<AgentPermissionRequest>("agent://permission_request", (e) => cb(e.payload)),
};
