"use client";

import { ChevronLeft, ChevronRight } from "lucide-react";
import type { PDFDocumentProxy, RenderTask } from "pdfjs-dist";
import { useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { ErrorNote, Loading } from "@/components/ui/feedback";
import { API_URL } from "@/lib/api";
import { matchingFragments } from "@/lib/highlight";

type Box = { left: number; top: number; width: number; height: number };

/** Shows one page at a time and highlights the passage on the page it opened at. */
export function PdfViewer({ documentId, page: initial, passage }: { documentId: string; page: number; passage?: string }) {
  const [pdf, setPdf] = useState<PDFDocumentProxy | null>(null);
  const [page, setPage] = useState(initial);
  const [error, setError] = useState<Error | null>(null);
  const [boxes, setBoxes] = useState<Box[] | null>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const marks = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let closed = false;
    let destroy = () => {};
    (async () => {
      // Loaded on demand: pdf.js needs browser APIs and is large.
      const pdfjs = await import("pdfjs-dist");
      pdfjs.GlobalWorkerOptions.workerSrc = new URL("pdfjs-dist/build/pdf.worker.min.mjs", import.meta.url).toString();
      if (closed) return;
      const task = pdfjs.getDocument({ url: `${API_URL}/api/documents/${documentId}/file` });
      destroy = () => void task.destroy();
      const loaded = await task.promise;
      if (!closed) setPdf(loaded);
    })().catch((e: Error) => !closed && setError(new Error(`The PDF could not be opened. ${e.message}`)));
    return () => {
      closed = true;
      destroy();
    };
  }, [documentId]);

  useEffect(() => {
    if (!pdf) return;
    let stale = false;
    let render: RenderTask | undefined;
    (async () => {
      const { Util } = await import("pdfjs-dist");
      const target = await pdf.getPage(page);
      if (stale || !canvas.current) return;
      const viewport = target.getViewport({ scale: 1.6 });
      canvas.current.width = viewport.width;
      canvas.current.height = viewport.height;
      render = target.render({ canvas: canvas.current, viewport });
      await render.promise;
      const items = (await target.getTextContent()).items.filter((item) => "str" in item);
      const found = passage && page === initial ? matchingFragments(items.map((i) => i.str), passage) : [];
      if (stale) return;
      setBoxes(
        found.map((i) => {
          const [, , , d, x, y] = Util.transform(viewport.transform, items[i].transform) as number[];
          const height = Math.abs(d) * 1.2;
          // Percentages keep the boxes aligned when CSS scales the canvas.
          return {
            left: (x / viewport.width) * 100,
            top: ((y - height * 0.85) / viewport.height) * 100,
            width: ((items[i].width * viewport.scale) / viewport.width) * 100,
            height: (height / viewport.height) * 100,
          };
        }),
      );
    })().catch((e: Error) => !stale && setError(new Error(`Page ${page} could not be drawn. ${e.message}`)));
    return () => {
      stale = true;
      render?.cancel();
    };
  }, [pdf, page, initial, passage]);

  useEffect(() => {
    if (boxes?.length) marks.current?.firstElementChild?.scrollIntoView({ block: "center" });
  }, [boxes]);

  const go = (next: number) => {
    setBoxes(null);
    setPage(next);
  };

  if (error) return <ErrorNote error={error} />;
  if (!pdf) return <Loading what="Opening the PDF" />;
  return (
    <div>
      <div className="sticky -top-4 z-10 -mx-1 mb-2 flex flex-wrap items-center gap-2 bg-surface px-1 py-2 text-sm">
        <Button aria-label="Previous page" disabled={page <= 1} onClick={() => go(page - 1)}>
          <ChevronLeft />
        </Button>
        <span className="tabular-nums">
          Page {page} of {pdf.numPages}
        </span>
        <Button aria-label="Next page" disabled={page >= pdf.numPages} onClick={() => go(page + 1)}>
          <ChevronRight />
        </Button>
        {page !== initial && <Button onClick={() => go(initial)}>Back to page {initial}</Button>}
        {passage && page === initial && boxes?.length === 0 && (
          <span className="text-xs text-muted">The passage is on this page but could not be highlighted.</span>
        )}
      </div>
      <div className="relative border border-line bg-white">
        <canvas ref={canvas} role="img" aria-label={`Page ${page} of the PDF`} className="block h-auto w-full" />
        <div ref={marks} aria-hidden>
          {boxes?.map((box, i) => (
            <span
              key={i}
              className="absolute bg-[#ffd54a]/45 mix-blend-multiply"
              style={{ left: `${box.left}%`, top: `${box.top}%`, width: `${box.width}%`, height: `${box.height}%` }}
            />
          ))}
        </div>
      </div>
    </div>
  );
}

export type PageTarget = { documentId: string; document: string; page: number; passage?: string };

export function PdfDialog({ target, onClose }: { target: PageTarget | null; onClose: () => void }) {
  return (
    <Dialog wide open={target !== null} onClose={onClose} title={target ? `${target.document}, page ${target.page}` : ""}>
      {target && (
        <>
          {target.passage && (
            <blockquote className="mb-3 border-l-2 border-accent pl-3 text-sm">{target.passage}</blockquote>
          )}
          <PdfViewer documentId={target.documentId} page={target.page} passage={target.passage} />
        </>
      )}
    </Dialog>
  );
}
