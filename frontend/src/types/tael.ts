export type ViewTab = "chat" | "documents" | "memory" | "models" | "agent" | "settings";

export type ThemeMode = "system" | "dark" | "light";
export type FontSizePreset = "sm" | "md" | "lg";
export type FontFamilyPreset = "system" | "sans" | "mono";
export type UiDensity = "comfortable" | "compact";

export interface AppearanceSettings {
  theme: ThemeMode;
  fontSize: FontSizePreset;
  fontFamily: FontFamilyPreset;
  density: UiDensity;
  sidebarCollapsed: boolean;
}

export interface ChatSession {
  id: string;
  user_id: string;
  title: string;
  model_id?: string | null;
  created_at?: string;
  updated_at?: string;
  ephemeral?: boolean;
}

export interface ChatMessage {
  id?: string;
  role: "system" | "user" | "assistant" | "tool";
  content: string;
  enhanced_prompt?: string | null;
}

export interface PromptAnalysis {
  primary_intent: string;
  secondary_intents: string[];
  complexity: "low" | "medium" | "high";
  clarity_score: number;
  ambiguity_reasons: string[];
  detected_languages: string[];
  detected_domains: string[];
  constraints: string[];
  needs_rag: boolean;
  needs_memory: boolean;
  needs_step_by_step: boolean;
  should_enhance: boolean;
  recommended_task_type: string;
  word_count: number;
}

export interface PromptDraft {
  draft_id: string;
  original_prompt: string;
  enhanced_prompt: string;
  status: "pending_review" | "approved" | "edited" | "skipped";
  method: "deterministic" | "model";
  analysis?: PromptAnalysis | null;
}

export interface MemorySettings {
  remember_chats: boolean;
  remember_personal_info: boolean;
  remember_long_term: boolean;
}

export interface MemoryItem {
  id: string;
  category: "personal" | "long_term" | "preference";
  content: string;
  created_at: string;
  updated_at: string;
}

export interface DocumentItem {
  id: string;
  filename: string;
  file_path: string;
  mime_type: string;
  file_size_bytes: number;
  status: "pending" | "indexed" | "failed";
  created_at: string;
}

export interface RagHit {
  chunk_id: string;
  filename: string;
  chunk_index: number;
  page_number?: number | null;
  section_title?: string | null;
  citation?: string;
  content: string;
  distance: number;
  rrf_score?: number;
}

export interface GlobalSearchResult {
  kind: "document" | "chat" | "memory";
  id: string;
  title: string;
  snippet: string;
  session_id?: string | null;
  document_id?: string | null;
  score: number;
}

export interface LocalModelInfo {
  id: string;
  name: string;
  file_path: string;
  size_mb: number;
}

export interface GgufMetadata {
  file_path: string;
  filename: string;
  valid_gguf: boolean;
  version: number;
  architecture: string;
  model_name: string;
  quantization: string;
  context_length: number;
  file_size_mb: number;
  estimated_ram_mb: number;
}

export interface ModelCompatibility {
  status: "fits" | "tight" | "exceeds";
  recommended_ctx: number;
  available_ram_mb: number;
  estimated_ram_mb: number;
  reason: string;
}

export interface ModelInspectResult {
  metadata: GgufMetadata;
  compatibility?: ModelCompatibility;
}

export interface UpdateManifest {
  version: string;
  build: string;
  release_notes: string;
  download_url: string;
  sha256: string;
  published_at?: string;
}

export interface UpdateCheckResult {
  status: "offline_blocked" | "unconfigured" | "up_to_date" | "update_available" | "error";
  current_version: string;
  update_available: boolean;
  message: string;
  manifest?: UpdateManifest;
}

export interface ModelHealth {
  loaded: boolean;
  generating: boolean;
  model_path: string | null;
  model_name: string | null;
  context_length?: number;
  threads?: number;
  rss_mb?: number;
}

export interface ModelStatistics {
  tokens_generated: number;
  tokens_per_second: number;
  peak_ram_mb: number;
  load_time_ms?: number;
}

export interface HardwareSnapshot {
  total_ram_mb: number;
  available_ram_mb: number;
  process_rss_mb: number;
  cpu_percent: number;
  tier: "normal" | "constrained" | "critical" | "emergency";
  warning_message: string | null;
}

export interface AdaptiveSettings {
  adaptiveEnabled: boolean;
  promptEnhancementEnabled: boolean;
  temperature: number;
  topP: number;
  maxTokens: number;
}

export type AgentState =
  | "Idle"
  | "Planning"
  | "WaitingApproval"
  | "Running"
  | "WaitingPermission"
  | "Paused"
  | "Completed"
  | "Cancelled"
  | "Failed";

export interface AgentPlanStep {
  id: number;
  step_index: number;
  action: string;
  tool: string;
  tool_name: string | null;
  reason: string;
  description: string;
  status: "pending" | "running" | "completed" | "skipped" | "failed";
  args: Record<string, unknown>;
}

export interface AgentPlan {
  goal: string;
  estimated_steps: number;
  source: string;
  primary_intent: string;
  steps: AgentPlanStep[];
}

export interface ToolManifest {
  name: string;
  category: string;
  description: string;
  permission: string;
  risk_level: "low" | "medium" | "high" | "critical";
  timeout: number;
  requires_workspace: boolean;
  destructive: boolean;
  enabled: boolean;
}

export interface AgentRunStatus {
  run_id: string;
  state: AgentState;
  plan: AgentPlan;
  memories_used: string[];
  tool_results: Array<Record<string, unknown>>;
  prepared_prompt: string;
}

export type AgentPermissionChoice = "allow_once" | "allow_session" | "deny";

export interface AgentPermissionRequest {
  request_id: string;
  run_id: string;
  step_index: number;
  tool_name: string;
  permission: string;
  risk_level: "low" | "medium" | "high" | "critical";
  scope: string;
  workspace?: string | null;
  reason: string;
  args: Record<string, unknown>;
}

export interface AuditLogEntry {
  id: string;
  action: string;
  tool_name?: string | null;
  scope?: string | null;
  decision: string;
  detail?: string | null;
  created_at: string;
}

export interface ProgressEvent {
  scope: "chat" | "agent";
  phase: string;
  label: string;
  state: "running" | "done" | "error";
  timestamp: string;
  run_id?: string | null;
  session_id?: string | null;
  detail?: string | null;
}

export interface PersistedAgentRun {
  id: string;
  session_id?: string | null;
  goal: string;
  workspace?: string | null;
  state: AgentState;
  summary?: string;
  error?: string | null;
  created_at: string;
  updated_at: string;
}
