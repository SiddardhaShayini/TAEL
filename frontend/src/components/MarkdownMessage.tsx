import React, { useEffect, useMemo, useState } from "react";
import { ensureShikiHighlighter, renderMarkdownHtml } from "@/lib/markdown";

interface MarkdownMessageProps {
  content: string;
}

export const MarkdownMessage = React.memo(function MarkdownMessage({
  content,
}: MarkdownMessageProps) {
  const [shikiReady, setShikiReady] = useState(false);

  useEffect(() => {
    let active = true;
    void ensureShikiHighlighter().then(() => {
      if (active) setShikiReady(true);
    });
    return () => {
      active = false;
    };
  }, []);

  const html = useMemo(() => renderMarkdownHtml(content), [content, shikiReady]);

  const handleClick = (e: React.MouseEvent<HTMLDivElement>) => {
    const target = e.target as HTMLElement;
    const btn = target.closest<HTMLButtonElement>("button[data-copy-code]");
    if (!btn) return;
    const encoded = btn.getAttribute("data-copy-code");
    if (!encoded) return;
    const decoded = decodeURIComponent(encoded);
    void navigator.clipboard.writeText(decoded).then(() => {
      const prev = btn.textContent;
      btn.textContent = "Copied";
      setTimeout(() => {
        btn.textContent = prev || "Copy";
      }, 1200);
    });
  };

  return (
    <div
      onClick={handleClick}
      className="prose prose-sm max-w-none break-words text-sm leading-relaxed text-foreground [&_p]:my-1.5 [&_ul]:my-1.5 [&_ul]:list-disc [&_ul]:pl-5 [&_ol]:my-1.5 [&_ol]:list-decimal [&_ol]:pl-5"
      dangerouslySetInnerHTML={{ __html: html }}
    />
  );
});
