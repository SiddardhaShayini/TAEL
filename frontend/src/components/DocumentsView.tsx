import React, { useEffect, useState } from "react";
import { FileText, FolderOpen, Search, Trash2, Upload } from "lucide-react";
import { getCurrentWebview } from "@tauri-apps/api/webview";
import { Button } from "@/components/ui/button";
import { isTauriRuntime, taelIpc } from "@/lib/ipc";
import type { DocumentItem, RagHit } from "@/types/tael";

interface DocumentsViewProps {
  documents: DocumentItem[];
  onIngestPath: (filePath: string) => Promise<void>;
  onDeleteDocument: (docId: string) => Promise<void>;
  onSearchRag: (query: string) => Promise<RagHit[]>;
}

export function DocumentsView({
  documents,
  onIngestPath,
  onDeleteDocument,
  onSearchRag,
}: DocumentsViewProps) {
  const [filePath, setFilePath] = useState("");
  const [ingesting, setIngesting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [hits, setHits] = useState<RagHit[]>([]);

  useEffect(() => {
    if (!isTauriRuntime()) return;
    let unlisten: (() => void) | undefined;
    void getCurrentWebview()
      .onDragDropEvent((event) => {
        if (event.payload.type === "drop" && event.payload.paths.length > 0) {
          const dropped = event.payload.paths[0];
          setFilePath(dropped);
        }
      })
      .then((fn) => {
        unlisten = fn;
      });
    return () => {
      if (unlisten) unlisten();
    };
  }, []);

  const handleIngest = async (e: React.FormEvent) => {
    e.preventDefault();
    const target = filePath.trim();
    if (!target) return;
    setIngesting(true);
    setError(null);
    try {
      await onIngestPath(target);
      setFilePath("");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setIngesting(false);
    }
  };

  const handleSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!query.trim()) return;
    const found = await onSearchRag(query.trim());
    setHits(found);
  };

  return (
    <div className="h-full overflow-y-auto p-6">
      <div className="mx-auto max-w-3xl space-y-6">
        <div>
          <h2 className="text-lg font-semibold">Local Documents & RAG</h2>
          <p className="text-xs text-muted-foreground">
            Ingest PDFs, Markdown, text files, or scanned images locally using pypdf, optional Tesseract OCR,
            and sqlite-vec (BAAI/bge-small-en-v1.5). Drag &amp; drop a file or enter its local path.
          </p>
        </div>

        <form onSubmit={handleIngest} className="flex gap-2">
          <input
            type="text"
            value={filePath}
            onChange={(e) => setFilePath(e.target.value)}
            placeholder="D:\path\to\document.pdf (or drag & drop / Browse)"
            className="flex-1 rounded-md border border-border bg-background px-3 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-primary"
          />
          <Button
            type="button"
            variant="outline"
            disabled={ingesting}
            onClick={() => {
              void taelIpc
                .pickDocumentFile()
                .then((picked) => {
                  if (picked) setFilePath(picked);
                })
                .catch((err) => setError(err instanceof Error ? err.message : String(err)));
            }}
          >
            <FolderOpen className="h-4 w-4" />
            Browse...
          </Button>
          <Button type="submit" disabled={ingesting || !filePath.trim()}>
            <Upload className="h-4 w-4" />
            {ingesting ? "Indexing..." : "Index Document"}
          </Button>
        </form>

        {error && (
          <div className="rounded-md border border-border bg-secondary/40 p-3 text-xs text-foreground">
            {error}
          </div>
        )}

        <div className="space-y-2">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
            Indexed Documents ({documents.length})
          </h3>
          {documents.length === 0 ? (
            <p className="rounded-md border border-border p-4 text-xs text-muted-foreground">
              No local documents indexed yet.
            </p>
          ) : (
            <div className="divide-y divide-border rounded-md border border-border">
              {documents.map((doc) => (
                <div key={doc.id} className="flex items-center justify-between px-4 py-2.5 text-xs">
                  <div className="flex items-center gap-2.5 overflow-hidden">
                    <FileText className="h-4 w-4 shrink-0 text-muted-foreground" />
                    <div className="truncate">
                      <p className="truncate font-medium">{doc.filename}</p>
                      <p className="truncate text-[11px] text-muted-foreground">
                        {doc.mime_type} &bull; {(doc.file_size_bytes / 1024).toFixed(1)} KB &bull;{" "}
                        status: {doc.status}
                      </p>
                    </div>
                  </div>
                  <Button
                    size="icon"
                    variant="ghost"
                    onClick={() => void onDeleteDocument(doc.id)}
                    title="Delete document"
                  >
                    <Trash2 className="h-4 w-4" />
                  </Button>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="space-y-2 border-t border-border pt-4">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
            Test Local Vector Retrieval
          </h3>
          <form onSubmit={handleSearch} className="flex gap-2">
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search indexed chunks..."
              className="flex-1 rounded-md border border-border bg-background px-3 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-primary"
            />
            <Button type="submit" variant="outline" disabled={!query.trim()}>
              <Search className="h-4 w-4" />
              Search
            </Button>
          </form>
          {hits.length > 0 && (
            <div className="space-y-2">
              {hits.map((h) => (
                <div key={h.chunk_id} className="rounded-md border border-border p-3 text-xs">
                  <p className="font-medium">
                    {h.filename} (chunk #{h.chunk_index}, distance {h.distance.toFixed(4)})
                  </p>
                  <p className="mt-1 text-muted-foreground">{h.content}</p>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
