"use client";

import { ExternalLink, RefreshCw, Trash2, Upload } from "lucide-react";
import { useState, type FormEvent } from "react";
import { PageHeader } from "@/components/app-shell";
import { PdfViewer } from "@/components/pdf-viewer";
import { Button, ConfirmButton } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Empty, ErrorNote, Loading, Status } from "@/components/ui/feedback";
import { Field, Input, Select } from "@/components/ui/fields";
import { api, isActive, useAction, useApi, useSettings, type Doc } from "@/lib/api";
import { bytes, label, when } from "@/lib/format";

function UploadForm({ limitMb }: { limitMb: number }) {
  const [problem, setProblem] = useState<Error | null>(null);
  const upload = useAction((form: FormData) => api<Doc>("/documents", { method: "POST", form }));

  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const element = e.currentTarget;
    const form = new FormData(element);
    const file = form.get("file") as File;
    upload.reset();
    if (!file.size) return setProblem(new Error("Choose a PDF file."));
    if (!file.name.toLowerCase().endsWith(".pdf")) return setProblem(new Error("Only PDF files are supported."));
    if (file.size > limitMb * 1024 * 1024) return setProblem(new Error(`The file is larger than ${limitMb} MB.`));
    setProblem(null);
    upload.mutate(form, { onSuccess: () => element.reset() });
  };

  return (
    <Card className="mb-4">
      <CardHeader title="Upload a PDF" note={`Up to ${limitMb} MB. Pages without text are reported, not guessed.`} />
      <form onSubmit={submit} className="grid items-end gap-3 p-4 sm:grid-cols-2 lg:grid-cols-[1.4fr_1fr_1fr_auto]">
        <Field label="File">
          <Input type="file" name="file" accept="application/pdf,.pdf" className="py-1 text-xs" />
        </Field>
        <Field label="Title (optional)">
          <Input name="title" maxLength={500} />
        </Field>
        <Field label="Source URL (optional)">
          <Input name="source_url" type="url" maxLength={2000} placeholder="https://" />
        </Field>
        <Button type="submit" variant="primary" size="md" disabled={upload.isPending}>
          <Upload /> {upload.isPending ? "Uploading…" : "Upload"}
        </Button>
        <div className="sm:col-span-full empty:hidden">
          <ErrorNote error={problem ?? upload.error} />
        </div>
      </form>
    </Card>
  );
}

function PageText({ id, page }: { id: string; page: number }) {
  const { data, error, isPending } = useApi<{ text: string }>(`/documents/${id}/pages/${page}`);
  if (isPending) return <Loading />;
  if (error) return <ErrorNote error={error} />;
  return <pre className="whitespace-pre-wrap break-words font-mono text-xs leading-relaxed">{data.text || "No text on this page."}</pre>;
}

function Inspect({ doc }: { doc: Doc }) {
  const { data, error, isPending } = useApi<Doc & { pages: { page_number: number; characters: number }[] }>(`/documents/${doc.id}`);
  const [page, setPage] = useState(1);
  const [view, setView] = useState<"text" | "pdf">("text");
  if (isPending) return <Loading />;
  if (error) return <ErrorNote error={error} />;
  return (
    <div className="space-y-3">
      <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm sm:grid-cols-4">
        {[
          ["Pages", data.page_count],
          ["Chunks, all indexes", data.chunk_count],
          ["Size", bytes(data.size_bytes)],
          ["Version", data.version],
        ].map(([name, v]) => (
          <div key={name}>
            <dt className="text-xs text-muted">{name}</dt>
            <dd>{v}</dd>
          </div>
        ))}
        <div className="col-span-full">
          <dt className="text-xs text-muted">SHA-256</dt>
          <dd className="break-all font-mono text-xs">{data.checksum}</dd>
        </div>
      </dl>
      {data.ocr_pages.length > 0 && (
        <p className="text-sm text-warn">
          No text layer on {data.ocr_pages.length === 1 ? "page" : "pages"} {data.ocr_pages.join(", ")}. These need OCR before they can be searched.
        </p>
      )}
      <div className="flex flex-wrap items-center gap-2 border-t border-line pt-3">
        <Button aria-pressed={view === "text"} variant={view === "text" ? "primary" : "outline"} onClick={() => setView("text")}>
          Extracted text
        </Button>
        <Button aria-pressed={view === "pdf"} variant={view === "pdf" ? "primary" : "outline"} onClick={() => setView("pdf")}>
          PDF
        </Button>
        {view === "text" && data.pages.length > 0 && (
          <Select aria-label="Page" className="w-auto" value={page} onChange={(e) => setPage(Number(e.target.value))}>
            {data.pages.map((p) => (
              <option key={p.page_number} value={p.page_number}>
                Page {p.page_number} ({p.characters.toLocaleString("en")} characters)
              </option>
            ))}
          </Select>
        )}
      </div>
      {view === "pdf" ? (
        <PdfViewer documentId={doc.id} page={page} />
      ) : data.pages.length ? (
        <PageText id={doc.id} page={page} />
      ) : (
        <Empty title="No extracted pages">{data.error}</Empty>
      )}
    </div>
  );
}

export function Documents() {
  const settings = useSettings();
  const { data, error, isPending, refetch } = useApi<Doc[]>("/documents", (d) => (d?.some((x) => isActive(x.status)) ? 1500 : false));
  const [open, setOpen] = useState<Doc | null>(null);
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("");
  const reprocess = useAction((id: string) => api(`/documents/${id}/reprocess`, { method: "POST" }));
  const remove = useAction((id: string) => api(`/documents/${id}`, { method: "DELETE" }));
  const admin = settings.data?.is_admin;
  const shown = data?.filter((d) => (!status || d.status === status) && `${d.title} ${d.filename}`.toLowerCase().includes(query.toLowerCase()));

  return (
    <>
      <PageHeader title="Documents" note="Uploaded PDFs, their processing state and what was extracted." />
      {admin && <UploadForm limitMb={settings.data!.ceilings.upload_mb} />}
      <div className="space-y-2 empty:hidden [&:not(:empty)]:mb-3">
        <ErrorNote error={reprocess.error} />
        <ErrorNote error={remove.error} />
      </div>
      <Card>
        <CardHeader title={data ? `${data.length} documents` : "Documents"}>
          <Input aria-label="Search documents" type="search" placeholder="Search" className="w-44" value={query} onChange={(e) => setQuery(e.target.value)} />
          <Select aria-label="Status" className="w-auto" value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="">Any status</option>
            {["ready", "pending", "processing", "needs_ocr", "failed"].map((s) => (
              <option key={s} value={s}>
                {label(s)}
              </option>
            ))}
          </Select>
        </CardHeader>
        {isPending ? (
          <Loading what="Loading documents" />
        ) : error ? (
          <div className="p-4">
            <ErrorNote error={error} retry={refetch} />
          </div>
        ) : !shown?.length ? (
          <Empty title={data.length ? "No documents match" : "No documents yet"}>
            {!data.length && (admin ? "Upload a PDF above to get started." : "An admin key is needed to upload. Add it in Settings.")}
          </Empty>
        ) : (
          <div className="overflow-x-auto">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Document</th>
                  <th>Status</th>
                  <th className="num">Pages</th>
                  <th className="num">Chunks</th>
                  <th>Added</th>
                  <th>
                    <span className="sr-only">Actions</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {shown.map((d) => (
                  <tr key={d.id}>
                    <td className="min-w-56">
                      <button type="button" className="cursor-pointer text-left font-medium text-accent hover:underline" onClick={() => setOpen(d)}>
                        {d.title}
                      </button>
                      <div className="flex flex-wrap items-center gap-x-2 text-xs text-muted">
                        <span className="break-all">{d.filename}</span>
                        {d.source_url && (
                          <a href={d.source_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 underline">
                            Source <ExternalLink aria-hidden className="size-3" />
                          </a>
                        )}
                      </div>
                      {d.error && <p className="mt-1 text-xs text-bad">{d.error}</p>}
                    </td>
                    <td>
                      <Status value={d.status} />
                    </td>
                    <td className="num">{d.page_count}</td>
                    <td className="num">{d.chunk_count}</td>
                    <td className="whitespace-nowrap text-muted">{when(d.created_at)}</td>
                    <td>
                      <div className="flex justify-end gap-1.5">
                        <Button onClick={() => setOpen(d)}>Inspect</Button>
                        {admin && (
                          <>
                            <Button aria-label={`Reprocess ${d.title}`} title="Reprocess" disabled={isActive(d.status) || reprocess.isPending} onClick={() => reprocess.mutate(d.id)}>
                              <RefreshCw />
                            </Button>
                            <ConfirmButton aria-label={`Delete ${d.title}`} confirm="Delete?" disabled={d.status === "processing" || remove.isPending} onConfirm={() => remove.mutate(d.id)}>
                              <Trash2 />
                            </ConfirmButton>
                          </>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
      <Dialog wide open={open !== null} onClose={() => setOpen(null)} title={open?.title ?? ""}>
        {open && <Inspect doc={open} />}
      </Dialog>
    </>
  );
}
