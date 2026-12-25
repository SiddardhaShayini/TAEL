import MarkdownIt from "markdown-it";
import { createHighlighter, type Highlighter } from "shiki";

let highlighterPromise: Promise<Highlighter> | null = null;
let cachedHighlighter: Highlighter | null = null;

const SUPPORTED_LANGS = [
  "python",
  "typescript",
  "javascript",
  "rust",
  "sql",
  "bash",
  "json",
  "toml",
  "markdown",
];

export async function ensureShikiHighlighter(): Promise<Highlighter> {
  if (cachedHighlighter) {
    return cachedHighlighter;
  }
  if (!highlighterPromise) {
    highlighterPromise = createHighlighter({
      themes: ["github-dark", "github-light"],
      langs: SUPPORTED_LANGS,
    }).then((hl) => {
      cachedHighlighter = hl;
      return hl;
    });
  }
  return highlighterPromise;
}

function escapeHtml(text: string): string {
  return text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

const md = new MarkdownIt({
  html: false,
  linkify: true,
  breaks: true,
  highlight: (code: string, lang: string): string => {
    const normalized = (lang || "text").toLowerCase().trim();
    const encoded = encodeURIComponent(code);
    const isDark =
      typeof document !== "undefined" && document.documentElement.classList.contains("dark");
    let bodyHtml = `<pre class="overflow-x-auto rounded-b-md ${
      isDark ? "bg-slate-950 text-slate-100" : "bg-slate-100 text-slate-900"
    } p-3 text-xs"><code>${escapeHtml(code)}</code></pre>`;

    if (cachedHighlighter && SUPPORTED_LANGS.includes(normalized)) {
      bodyHtml = cachedHighlighter.codeToHtml(code, {
        lang: normalized,
        theme: isDark ? "github-dark" : "github-light",
      });
    }

    return (
      `<div class="my-2 overflow-hidden rounded-md border border-border">` +
      `<div class="flex items-center justify-between bg-slate-900 px-3 py-1 text-[11px] text-slate-300">` +
      `<span>${escapeHtml(normalized)}</span>` +
      `<button type="button" data-copy-code="${encoded}" class="rounded px-1.5 py-0.5 text-[11px] hover:bg-slate-800">Copy</button>` +
      `</div>` +
      `<div class="shiki-container text-xs [&>pre]:overflow-x-auto [&>pre]:p-3">${bodyHtml}</div>` +
      `</div>`
    );
  },
});

const SAFE_PROTOCOLS = /^(https?:|mailto:|#|\/)/i;

md.validateLink = (url: string): boolean => {
  const trimmed = url.trim();
  if (!trimmed) return false;
  if (trimmed.startsWith("//")) return false;
  if (trimmed.includes(":")) {
    return SAFE_PROTOCOLS.test(trimmed);
  }
  return true;
};

export function renderMarkdownHtml(markdown: string): string {
  return md.render(markdown);
}
