import React, { useEffect, useRef, useState } from "react";
import { BookmarkPlus, Check, Download, FileSearch, Paperclip, RotateCcw, Send, Sparkles, Square, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { MarkdownMessage } from "@/components/MarkdownMessage";
import { isTauriRuntime, taelIpc } from "@/lib/ipc";
import type { ChatMessage, MemoryItem, ModelHealth, PromptDraft } from "@/types/tael";

interface ChatViewProps {
  messages: ChatMessage[];
  streamingText: string;
  isGenerating: boolean;
  modelHealth: ModelHealth;
  promptEnhancementEnabled: boolean;
  pendingDraft: PromptDraft | null;
  useRag: boolean;
  focusedDocument: { id: string; name: string } | null;
  onToggleRag: (val: boolean) => void;
  onClearFocusedDocument: () => void;
  onUploadFileInChat: () => Promise<string | null>;
  onSubmitRawPrompt: (raw: string) => void;
  onResolveDraft: (action: "approve" | "edit" | "skip", edited?: string) => void;
  onSaveToMemory: (category: MemoryItem["category"], content: string) => void;
  onRegenerateLast?: () => void;
  onExportChat?: () => void;
  onStopGeneration: () => void;
  onLoadDefaultModel: () => void;
}

export function ChatView({
  messages,
  streamingText,
  isGenerating,
  modelHealth,
  promptEnhancementEnabled,
  pendingDraft,
  useRag,
  focusedDocument,
  onToggleRag,
  onClearFocusedDocument,
  onUploadFileInChat,
  onSubmitRawPrompt,
  onResolveDraft,
  onSaveToMemory,
  onRegenerateLast,
  onExportChat,
  onStopGeneration,
  onLoadDefaultModel,
}: ChatViewProps) {
  const [input, setInput] = useState("");
  const [editedDraft, setEditedDraft] = useState("");
  const [uploading, setUploading] = useState(false);
  const [progressLabel, setProgressLabel] = useState<string | null>(null);
  const [offlineHint, setOfflineHint] = useState<string | null>(null);
  const bottomRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!isTauriRuntime()) return;
    let unlisten: (() => void) | undefined;
    void taelIpc
      .onProgress((ev) => {
        if (ev.scope !== "chat") return;
        if (ev.phase === "offline_notice") {
          setOfflineHint(ev.label);
          return;
        }
        setProgressLabel(ev.label);
      })
      .then((fn) => {
        unlisten = fn;
      });
    return () => {
      unlisten?.();
    };
  }, []);

  useEffect(() => {
    if (!isGenerating) {
      setProgressLabel(null);
    }
  }, [isGenerating]);

  useEffect(() => {
    if (pendingDraft) {
      setEditedDraft(pendingDraft.enhanced_prompt);
    }
  }, [pendingDraft]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length, streamingText]);

  const handleSend = (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = input.trim();
    if (!trimmed || isGenerating || pendingDraft) return;
    setInput("");
    setOfflineHint(null);
    setProgressLabel("Understanding your request…");
    onSubmitRawPrompt(trimmed);
  };

  return (
    <div className="flex h-full flex-col">
      {!modelHealth.loaded && (
        <div className="flex items-center justify-between border-b border-border bg-secondary/40 px-4 py-2 text-xs">
          <span className="text-muted-foreground">
            No GGUF model loaded yet. Load the default model to start chatting locally.
          </span>
          <Button size="sm" variant="outline" onClick={onLoadDefaultModel}>
            Load Default Model
          </Button>
        </div>
      )}

      <div className="flex-1 overflow-y-auto px-6 py-4">
        {messages.length === 0 && !streamingText ? (
          <div className="flex h-full flex-col items-center justify-center text-center">
            <h2 className="text-lg font-semibold">How can I help today?</h2>
            <p className="mt-1 max-w-md text-xs text-muted-foreground">
              100% local inference on your machine.{" "}
              {promptEnhancementEnabled
                ? "Prompt enhancement will show a preview before sending."
                : "Direct send mode active."}
            </p>
          </div>
        ) : (
          <div className="mx-auto max-w-3xl space-y-4">
            {messages.map((msg, idx) => (
              <div
                key={msg.id ?? idx}
                className={
                  msg.role === "user"
                    ? "ml-auto max-w-[85%] rounded-lg bg-primary px-4 py-2.5 text-sm text-primary-foreground"
                    : "rounded-lg border border-border bg-background px-4 py-3"
                }
              >
                {msg.role === "user" ? (
                  <p className="whitespace-pre-wrap">{msg.content}</p>
                ) : (
                  <MarkdownMessage content={msg.content} />
                )}
                <div className="mt-1.5 flex items-center justify-end gap-1.5 opacity-70 hover:opacity-100">
                  <button
                    type="button"
                    onClick={() => onSaveToMemory("long_term", msg.content.slice(0, 220))}
                    className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[10px] hover:bg-secondary/60"
                    title="Save this message to Long-Term Memory"
                  >
                    <BookmarkPlus className="h-3 w-3" />
                    Remember
                  </button>
                  {msg.role === "assistant" && idx === messages.length - 1 && !isGenerating && onRegenerateLast && (
                    <button
                      type="button"
                      onClick={onRegenerateLast}
                      className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[10px] hover:bg-secondary/60"
                      title="Regenerate last response"
                    >
                      <RotateCcw className="h-3 w-3" />
                      Regenerate
                    </button>
                  )}
                </div>
              </div>
            ))}

            {streamingText && (
              <div className="rounded-lg border border-border bg-background px-4 py-3">
                <MarkdownMessage content={streamingText} />
              </div>
            )}
            {isGenerating && progressLabel && (
              <div
                role="status"
                aria-live="polite"
                className="flex items-center gap-2 px-1 text-xs text-muted-foreground"
              >
                <span className="inline-block h-2 w-2 animate-pulse rounded-full bg-primary/70" />
                <span>{progressLabel}</span>
              </div>
            )}
            {offlineHint && (
              <div className="px-1 text-[11px] text-muted-foreground/90">
                {offlineHint}
              </div>
            )}
            <div ref={bottomRef} />
          </div>
        )}
      </div>

      {pendingDraft && (
        <div className="border-t border-border bg-secondary/40 px-6 py-3">
          <div className="mx-auto max-w-3xl space-y-2">
            <div className="flex items-center justify-between text-xs font-medium">
              <span className="flex items-center gap-1.5">
                <Sparkles className="h-3.5 w-3.5" />
                Enhanced Prompt Preview (Human Verification Required)
              </span>
              <span className="text-muted-foreground">Original: {pendingDraft.original_prompt}</span>
            </div>
            {pendingDraft.analysis && (
              <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                <span className="rounded bg-secondary px-2 py-0.5 font-medium">
                  Intent: {pendingDraft.analysis.primary_intent.replace(/_/g, " ")}
                </span>
                <span className="rounded bg-secondary px-2 py-0.5">
                  Complexity: {pendingDraft.analysis.complexity}
                </span>
                {pendingDraft.analysis.detected_languages.length > 0 && (
                  <span className="rounded bg-secondary px-2 py-0.5">
                    Stack: {pendingDraft.analysis.detected_languages.join(", ")}
                  </span>
                )}
                {pendingDraft.analysis.ambiguity_reasons.length > 0 && (
                  <span className="text-muted-foreground">
                    Hint: {pendingDraft.analysis.ambiguity_reasons[0]}
                  </span>
                )}
              </div>
            )}
            <textarea
              value={editedDraft}
              onChange={(e) => setEditedDraft(e.target.value)}
              rows={3}
              className="w-full rounded-md border border-border bg-background p-2.5 text-xs focus:outline-none focus:ring-2 focus:ring-primary"
            />
            <div className="flex flex-wrap gap-2">
              <Button
                size="sm"
                onClick={() => {
                  const changed = editedDraft.trim() !== pendingDraft.enhanced_prompt.trim();
                  onResolveDraft(changed ? "edit" : "approve", editedDraft);
                }}
              >
                <Check className="h-3.5 w-3.5" />
                {editedDraft.trim() !== pendingDraft.enhanced_prompt.trim()
                  ? "Send Edited"
                  : "Approve & Send"}
              </Button>
              <Button size="sm" variant="outline" onClick={() => onResolveDraft("skip")}>
                <X className="h-3.5 w-3.5" />
                Use Original
              </Button>
            </div>
          </div>
        </div>
      )}

      <form onSubmit={handleSend} className="border-t border-border px-6 py-3">
        <div className="mx-auto max-w-3xl space-y-2">
          <div className="flex items-center justify-between text-xs text-muted-foreground">
            <div className="flex items-center gap-3">
              <label className="flex cursor-pointer items-center gap-1.5">
                <input
                  type="checkbox"
                  checked={useRag}
                  onChange={(e) => onToggleRag(e.target.checked)}
                  className="rounded border-border"
                />
                <FileSearch className="h-3.5 w-3.5" />
                <span>Use Local Documents (RAG)</span>
              </label>
              <Button
                type="button"
                size="sm"
                variant="ghost"
                disabled={uploading || isGenerating}
                onClick={() => {
                  setUploading(true);
                  void onUploadFileInChat().finally(() => setUploading(false));
                }}
              >
                <Paperclip className="h-3.5 w-3.5" />
                {uploading ? "Indexing..." : "Upload File"}
              </Button>
              {messages.length > 0 && onExportChat && (
                <Button type="button" size="sm" variant="ghost" onClick={onExportChat} title="Copy Markdown export">
                  <Download className="h-3.5 w-3.5" />
                  Export
                </Button>
              )}
              {focusedDocument && (
                <span className="inline-flex items-center gap-1 rounded bg-secondary px-2 py-0.5 text-[11px] text-foreground">
                  Focused: {focusedDocument.name}
                  <button
                    type="button"
                    onClick={onClearFocusedDocument}
                    className="hover:opacity-70"
                    title="Search all indexed documents"
                  >
                    <X className="h-3 w-3" />
                  </button>
                </span>
              )}
            </div>
            {isGenerating && (
              <Button type="button" size="sm" variant="outline" onClick={onStopGeneration}>
                <Square className="h-3.5 w-3.5" />
                Stop Generation
              </Button>
            )}
          </div>
          <div className="flex gap-2">
            <textarea
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  handleSend(e);
                }
              }}
              placeholder="Message Assistant... (Shift+Enter for new line)"
              rows={2}
              disabled={isGenerating || Boolean(pendingDraft)}
              className="flex-1 resize-none rounded-md border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary disabled:opacity-50"
            />
            <Button
              type="submit"
              disabled={!input.trim() || isGenerating || Boolean(pendingDraft)}
              className="self-end"
            >
              <Send className="h-4 w-4" />
            </Button>
          </div>
        </div>
      </form>
    </div>
  );
}
