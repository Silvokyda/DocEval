"use client";

import { FileSearch } from "lucide-react";
import { useState } from "react";
import type { PageTarget } from "@/components/pdf-viewer";
import { Badge, ErrorNote } from "@/components/ui/feedback";
import type { Answer, Hit } from "@/lib/api";
import { label } from "@/lib/format";

type Open = (target: PageTarget) => void;

export function HitCard({ hit, onOpen, relevant }: { hit: Hit; onOpen: Open; relevant?: boolean }) {
  const [full, setFull] = useState(false);
  // PDF extraction leaves runs of blank lines that carry no meaning.
  const text = hit.text.replace(/\s*\n\s*/g, "\n");
  const long = text.length > 320;
  return (
    <li className="border-b border-line px-3 py-2.5 last:border-b-0">
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs">
        <span className="font-mono text-muted">#{hit.rank}</span>
        <button
          type="button"
          className="inline-flex min-w-0 cursor-pointer items-center gap-1 font-medium text-accent hover:underline"
          onClick={() => onOpen({ documentId: hit.document_id, document: hit.title, page: hit.page_number, passage: hit.text })}
        >
          <FileSearch aria-hidden className="size-3 shrink-0" />
          <span className="truncate">{hit.title}</span>
          <span className="shrink-0">p. {hit.page_number}</span>
        </button>
        {relevant && <Badge tone="good">Expected page</Badge>}
        <span className="ml-auto font-mono tabular-nums" title="Final score for this strategy">
          {hit.score.toFixed(3)}
        </span>
      </div>
      <p className="mt-1 whitespace-pre-line break-words text-xs leading-relaxed">
        {full || !long ? text : `${text.slice(0, 320)}…`}
      </p>
      <div className="mt-1 flex flex-wrap items-center gap-x-3 text-xs text-muted">
        {Object.entries(hit.components).map(([name, value]) => (
          <span key={name}>
            {label(name)} <span className="font-mono tabular-nums">{Number.isInteger(value) ? value : value.toFixed(3)}</span>
          </span>
        ))}
        {long && (
          <button type="button" className="cursor-pointer underline" onClick={() => setFull(!full)}>
            {full ? "Show less" : "Show all"}
          </button>
        )}
      </div>
    </li>
  );
}

const REASONS: Record<string, string> = {
  no_valid_citation: "The model answered without a valid citation, so the answer was withheld.",
  no_context: "Retrieval returned nothing to answer from.",
};

/** The answer with [S1]-style markers turned into buttons that open the cited page. */
export function AnswerView({ answer, onOpen }: { answer: Answer; onOpen: Open }) {
  const open = (source: string) => {
    const c = answer.citations.find((x) => x.source === source);
    if (c) onOpen({ documentId: c.document_id, document: c.document, page: c.page_number, passage: c.quote_verified && c.quote ? c.quote : c.evidence });
  };
  const known = new Set(answer.citations.map((c) => c.source));
  return (
    <div className="space-y-3">
      {!answer.sufficient_evidence && (
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <Badge tone="warn">Not answered</Badge>
          <span className="text-muted">
            {REASONS[answer.abstention_reason ?? ""] ?? "The retrieved passages do not contain enough evidence."}
          </span>
        </div>
      )}
      <p className="whitespace-pre-line break-words text-sm leading-relaxed">
        {answer.answer.split(/(\[S\d+\])/).map((part, i) => {
          const source = /^\[(S\d+)\]$/.exec(part)?.[1];
          return source && known.has(source) ? (
            <button
              key={i}
              type="button"
              aria-label={`Open citation ${source}`}
              className="mx-0.5 cursor-pointer rounded bg-accent/15 px-1 font-mono text-xs text-accent hover:bg-accent/25"
              onClick={() => open(source)}
            >
              {source}
            </button>
          ) : (
            part
          );
        })}
      </p>
      {answer.citations.length > 0 && (
        <ul className="space-y-2">
          {answer.citations.map((c) => (
            <li key={`${c.source}-${c.quote}`} className="rounded border border-line p-2.5 text-xs">
              <div className="flex flex-wrap items-center gap-2">
                <button type="button" className="cursor-pointer break-words text-left font-medium text-accent hover:underline" onClick={() => open(c.source)}>
                  <span className="font-mono">{c.source}</span> {c.document}, page {c.page_number}
                </button>
                <Badge tone={c.quote_verified ? "good" : "warn"}>{c.quote_verified ? "Quote found on page" : "Quote not verbatim"}</Badge>
              </div>
              <p className="mt-1 break-words text-muted">{c.quote || c.evidence}</p>
            </li>
          ))}
        </ul>
      )}
      {answer.invalid_citations.length > 0 && (
        <ErrorNote error={new Error(`The model cited sources that were not provided: ${answer.invalid_citations.join(", ")}`)} />
      )}
    </div>
  );
}
