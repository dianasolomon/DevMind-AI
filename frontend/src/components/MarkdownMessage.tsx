'use client';

import React from 'react';
import ReactMarkdown, { Components } from 'react-markdown';
import remarkGfm from 'remark-gfm';

/**
 * Renders an AI answer written in Markdown (code blocks, bold, lists, tables).
 * Raw HTML in the answer is not rendered, so LLM output cannot inject markup.
 */
const components: Components = {
  p: ({ children }) => <p className="my-2 first:mt-0 last:mb-0">{children}</p>,
  strong: ({ children }) => <strong className="font-semibold text-slate-100">{children}</strong>,
  em: ({ children }) => <em className="italic">{children}</em>,
  h1: ({ children }) => <h3 className="mt-3 mb-1.5 text-sm font-semibold text-slate-100">{children}</h3>,
  h2: ({ children }) => <h3 className="mt-3 mb-1.5 text-sm font-semibold text-slate-100">{children}</h3>,
  h3: ({ children }) => <h4 className="mt-3 mb-1 font-semibold text-slate-100">{children}</h4>,
  h4: ({ children }) => <h4 className="mt-3 mb-1 font-semibold text-slate-100">{children}</h4>,
  ul: ({ children }) => <ul className="my-2 ml-5 list-disc space-y-1">{children}</ul>,
  ol: ({ children }) => <ol className="my-2 ml-5 list-decimal space-y-1">{children}</ol>,
  li: ({ children }) => <li className="pl-0.5">{children}</li>,
  a: ({ href, children }) => (
    <a href={href} target="_blank" rel="noopener noreferrer" className="text-violet-300 underline">
      {children}
    </a>
  ),
  blockquote: ({ children }) => (
    <blockquote className="my-2 border-l-2 border-violet-500/60 pl-3 text-slate-300">{children}</blockquote>
  ),
  hr: () => <hr className="my-3 border-slate-700" />,
  pre: ({ children }) => (
    <pre className="my-2 overflow-x-auto rounded-lg border border-slate-700/70 bg-[#0b1020] p-3 font-mono text-[12px] leading-relaxed text-slate-200">
      {children}
    </pre>
  ),
  code: ({ className, children }) =>
    // Fenced blocks get a language-* class and are wrapped by <pre> above.
    className ? (
      <code className={className}>{children}</code>
    ) : (
      <code className="rounded bg-slate-800/80 px-1 py-0.5 font-mono text-[0.92em] text-violet-200">
        {children}
      </code>
    ),
  table: ({ children }) => (
    <div className="my-2 overflow-x-auto">
      <table className="w-full border-collapse text-left">{children}</table>
    </div>
  ),
  th: ({ children }) => <th className="border border-slate-700 px-2 py-1 font-semibold">{children}</th>,
  td: ({ children }) => <td className="border border-slate-700 px-2 py-1 align-top">{children}</td>,
};

export default function MarkdownMessage({ content }: { content: string }) {
  return (
    <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>
      {content}
    </ReactMarkdown>
  );
}
