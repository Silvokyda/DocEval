"use client";

import { Copy, Download, Pencil, Plus, ShieldCheck, Trash2, Upload } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { useState, type FormEvent } from "react";
import { PageHeader } from "@/components/app-shell";
import { Button, ConfirmButton } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Badge, Empty, ErrorNote, Loading, Status } from "@/components/ui/feedback";
import { Check, Field, Input, Select, Textarea } from "@/components/ui/fields";
import { API_URL, CATEGORIES, api, useAction, useApi, useSettings, type CaseInput, type Dataset, type DatasetDetail, type Doc, type EvalCase, type Source } from "@/lib/api";
import { label, when } from "@/lib/format";
import { cn } from "@/lib/utils";

const REVIEW = ["unreviewed", "source_checked", "human_reviewed"] as const;

function NameForm({ initial = "", action, onSubmit, pending, error }: { initial?: string; action: string; onSubmit: (v: { name: string; description: string }) => void; pending: boolean; error: Error | null }) {
  return (
    <form
      className="space-y-3"
      onSubmit={(e) => {
        e.preventDefault();
        const form = new FormData(e.currentTarget);
        onSubmit({ name: String(form.get("name")).trim(), description: String(form.get("description")).trim() });
      }}
    >
      <Field label="Name">
        <Input name="name" required maxLength={200} defaultValue={initial} autoFocus />
      </Field>
      <Field label="Description">
        <Textarea name="description" maxLength={5000} />
      </Field>
      <ErrorNote error={error} />
      <Button type="submit" variant="primary" size="md" disabled={pending}>
        {action}
      </Button>
    </form>
  );
}

function ImportForm({ id, onDone }: { id: string; onDone: (counts: Record<string, number>) => void }) {
  const [content, setContent] = useState("");
  const [format, setFormat] = useState<"json" | "csv">("json");
  const run = useAction((v: { format: string; content: string }) => api<Record<string, number>>(`/datasets/${id}/import`, { method: "POST", json: v }), onDone);
  return (
    <form
      className="space-y-3"
      onSubmit={(e) => {
        e.preventDefault();
        run.mutate({ format, content });
      }}
    >
      <p className="text-sm text-muted">
        Cases with an existing key are replaced. One invalid row rejects the whole file. Imported cases start as unreviewed.
      </p>
      <div className="grid gap-3 sm:grid-cols-[1fr_8rem]">
        <Field label="File">
          <Input
            type="file"
            accept=".json,.csv"
            className="py-1 text-xs"
            onChange={async (e) => {
              const file = e.target.files?.[0];
              if (!file) return;
              setFormat(file.name.toLowerCase().endsWith(".csv") ? "csv" : "json");
              setContent(await file.text());
            }}
          />
        </Field>
        <Field label="Format">
          <Select value={format} onChange={(e) => setFormat(e.target.value as "json" | "csv")}>
            <option value="json">JSON</option>
            <option value="csv">CSV</option>
          </Select>
        </Field>
      </div>
      <Field label="Or paste the content">
        <Textarea required className="min-h-40 font-mono text-xs" value={content} onChange={(e) => setContent(e.target.value)} />
      </Field>
      <ErrorNote error={run.error} />
      <Button type="submit" variant="primary" size="md" disabled={run.isPending}>
        {run.isPending ? "Importing…" : "Import cases"}
      </Button>
    </form>
  );
}

const blank: CaseInput = {
  key: "",
  question: "",
  expected_answer: "",
  answer_type: "text",
  must_include: [],
  expected_sources: [],
  answerable: true,
  difficulty: "medium",
  category: "factual",
  notes: "",
};

type SourceDraft = Omit<Source, "pages"> & { pages: string };

function CaseForm({ datasetId, initial, onDone }: { datasetId: string; initial: EvalCase | null; onDone: () => void }) {
  const documents = useApi<Doc[]>("/documents");
  const [value, setValue] = useState<CaseInput>(initial ?? blank);
  const [phrases, setPhrases] = useState((initial?.must_include ?? []).join("\n"));
  const [sources, setSources] = useState<SourceDraft[]>((initial?.expected_sources ?? []).map((s) => ({ ...s, pages: s.pages.join(", ") })));
  const [problem, setProblem] = useState<Error | null>(null);
  const save = useAction(
    (v: CaseInput) => api(`/datasets/${datasetId}/cases${initial ? `/${initial.id}` : ""}`, { method: initial ? "PUT" : "POST", json: v }),
    onDone,
  );
  const set = (patch: Partial<CaseInput>) => setValue({ ...value, ...patch });
  const setSource = (i: number, patch: Partial<SourceDraft>) => setSources(sources.map((s, n) => (n === i ? { ...s, ...patch } : s)));

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const parsed = sources.map((s) => ({ ...s, pages: s.pages.split(/[\s,]+/).filter(Boolean).map(Number) }));
    if (value.answerable && parsed.some((s) => !s.document || !s.pages.length || s.pages.some((p) => !Number.isInteger(p) || p < 1)))
      return setProblem(new Error("Each source needs a document and page numbers such as 3, 7."));
    setProblem(null);
    save.mutate({
      key: value.key,
      question: value.question,
      expected_answer: value.answerable ? value.expected_answer : "",
      answer_type: value.answer_type,
      must_include: phrases.split("\n").map((p) => p.trim()).filter(Boolean),
      expected_sources: value.answerable ? parsed : [],
      answerable: value.answerable,
      difficulty: value.difficulty,
      category: value.category,
      notes: value.notes,
    });
  };

  return (
    <form onSubmit={submit} className="space-y-3">
      <div className="grid gap-3 sm:grid-cols-3">
        <Field label="Key">
          <Input required maxLength={100} value={value.key} onChange={(e) => set({ key: e.target.value })} />
        </Field>
        <Field label="Category">
          <Select value={value.category} onChange={(e) => set({ category: e.target.value })}>
            {CATEGORIES.map((c) => (
              <option key={c} value={c}>
                {label(c)}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Difficulty">
          <Select value={value.difficulty} onChange={(e) => set({ difficulty: e.target.value as CaseInput["difficulty"] })}>
            {["easy", "medium", "hard"].map((d) => (
              <option key={d} value={d}>
                {label(d)}
              </option>
            ))}
          </Select>
        </Field>
      </div>
      <Field label="Question">
        <Textarea required minLength={3} value={value.question} onChange={(e) => set({ question: e.target.value })} />
      </Field>
      <Check label="The documents contain the answer" checked={value.answerable} onChange={(e) => set({ answerable: e.target.checked })} />
      {value.answerable && (
        <>
          <div className="grid gap-3 sm:grid-cols-[1fr_9rem]">
            <Field label="Expected answer">
              <Textarea required value={value.expected_answer} onChange={(e) => set({ expected_answer: e.target.value })} />
            </Field>
            <Field label="Answer type">
              <Select value={value.answer_type} onChange={(e) => set({ answer_type: e.target.value as CaseInput["answer_type"] })}>
                <option value="text">Text</option>
                <option value="numeric">Number</option>
              </Select>
            </Field>
          </div>
          <Field label="Required phrases, one per line" hint="Every line must appear in the answer. Separate accepted variants with |, for example 31|thirty-one.">
            <Textarea value={phrases} onChange={(e) => setPhrases(e.target.value)} />
          </Field>
          <fieldset className="space-y-2">
            <legend className="text-xs font-medium text-muted">Expected sources</legend>
            {sources.map((s, i) => (
              <div key={i} className="space-y-2 rounded border border-line p-3">
                <div className="grid gap-2 sm:grid-cols-[1fr_7rem_7rem_auto]">
                  <Field label="Document">
                    <Select value={s.document} onChange={(e) => setSource(i, { document: e.target.value })}>
                      <option value="">Choose…</option>
                      {[...new Set([s.document, ...(documents.data ?? []).map((d) => d.filename)])].filter(Boolean).map((f) => (
                        <option key={f}>{f}</option>
                      ))}
                    </Select>
                  </Field>
                  <Field label="Pages">
                    <Input value={s.pages} onChange={(e) => setSource(i, { pages: e.target.value })} placeholder="3, 7" />
                  </Field>
                  <Field label="Group">
                    <Input value={s.any_of} onChange={(e) => setSource(i, { any_of: e.target.value })} placeholder="optional" />
                  </Field>
                  <Button className="self-end" size="md" aria-label={`Remove source ${i + 1}`} onClick={() => setSources(sources.filter((_, n) => n !== i))}>
                    <Trash2 />
                  </Button>
                </div>
                <Field label="Evidence quote, copied from the page">
                  <Textarea value={s.evidence} onChange={(e) => setSource(i, { evidence: e.target.value })} />
                </Field>
              </div>
            ))}
            <p className="text-xs text-muted">Sources that share a group name are alternatives: finding any one of them is enough.</p>
            <Button onClick={() => setSources([...sources, { document: "", pages: "", evidence: "", relevance: 1, any_of: "" }])}>
              <Plus /> Add source
            </Button>
          </fieldset>
        </>
      )}
      <Field label="Notes">
        <Textarea value={value.notes} onChange={(e) => set({ notes: e.target.value })} />
      </Field>
      <ErrorNote error={problem ?? save.error} />
      <Button type="submit" variant="primary" size="md" disabled={save.isPending}>
        {save.isPending ? "Saving…" : "Save case"}
      </Button>
      {initial && <p className="text-xs text-muted">Saving a changed case resets its review.</p>}
    </form>
  );
}

function ReviewForm({ datasetId, item, onDone }: { datasetId: string; item: EvalCase; onDone: () => void }) {
  const [reviewer, setReviewer] = useState(item.reviewer ?? "");
  const review = useAction((approved: boolean) => api(`/datasets/${datasetId}/cases/${item.id}/review`, { method: "POST", json: { approved, reviewer } }), onDone);
  return (
    <div className="space-y-2 border-t border-line pt-3">
      <p className="text-sm text-muted">Approve only after you have read the cited pages and agree with the question and the answer.</p>
      <div className="flex flex-wrap items-end gap-2">
        <Field label="Your name" className="w-56">
          <Input value={reviewer} maxLength={200} onChange={(e) => setReviewer(e.target.value)} />
        </Field>
        <Button variant="primary" size="md" disabled={!reviewer.trim() || review.isPending} onClick={() => review.mutate(true)}>
          Mark as reviewed
        </Button>
        {item.review_status === "human_reviewed" && (
          <Button size="md" disabled={review.isPending} onClick={() => review.mutate(false)}>
            Withdraw review
          </Button>
        )}
      </div>
      <ErrorNote error={review.error} />
    </div>
  );
}

function CaseView({ datasetId, item, admin, onDone }: { datasetId: string; item: EvalCase; admin: boolean; onDone: () => void }) {
  return (
    <div className="space-y-3 text-sm">
      <div className="flex flex-wrap gap-1.5">
        <Status value={item.review_status} />
        <Badge>{label(item.category)}</Badge>
        <Badge>{label(item.difficulty)}</Badge>
        {item.reviewer && <span className="text-xs text-muted">by {item.reviewer}, {when(item.reviewed_at)}</span>}
      </div>
      <p className="font-medium">{item.question}</p>
      <p>{item.answerable ? item.expected_answer : "The documents do not contain the answer. The system should decline."}</p>
      {item.must_include.length > 0 && (
        <p className="text-muted">
          Must include: {item.must_include.map((p) => p.split("|").join(" or ")).join("; ")}
        </p>
      )}
      {item.expected_sources.map((s, i) => (
        <div key={i} className="rounded border border-line p-2.5 text-xs">
          <p className="font-medium">
            {s.document}, {s.pages.length > 1 ? "pages" : "page"} {s.pages.join(", ")}
            {s.any_of && <span className="font-normal text-muted"> (any in group “{s.any_of}”)</span>}
          </p>
          <p className="mt-1 text-muted">{s.evidence || "No quote"}</p>
        </div>
      ))}
      {item.notes && <p className="text-muted">{item.notes}</p>}
      {admin && <ReviewForm datasetId={datasetId} item={item} onDone={onDone} />}
    </div>
  );
}

type Check = { key: string; checked: boolean; problems: string[] };
type Modal = { kind: "import" | "duplicate" | "new" } | { kind: "edit" | "view"; item: EvalCase };

function Detail({ id, admin, onGone, onOpen }: { id: string; admin: boolean; onGone: () => void; onOpen: (id: string) => void }) {
  const { data, error, isPending, refetch } = useApi<DatasetDetail>(`/datasets/${id}`);
  const [modal, setModal] = useState<Modal | null>(null);
  const [category, setCategory] = useState("");
  const [review, setReview] = useState("");
  const [query, setQuery] = useState("");
  const [message, setMessage] = useState("");
  const close = () => setModal(null);
  const check = useAction(
    () => api<Check[]>(`/datasets/${id}/check-sources`, { method: "POST" }),
    (r) => setMessage(`${r.filter((x) => x.checked).length} of ${r.length} cases have quotes that were found on their pages.`),
  );
  const duplicate = useAction((v: { name: string; description: string }) => api<Dataset>(`/datasets/${id}/duplicate`, { method: "POST", json: v }), (d) => {
    close();
    onOpen(d.id);
  });
  const removeCase = useAction((caseId: string) => api(`/datasets/${id}/cases/${caseId}`, { method: "DELETE" }));
  const remove = useAction(() => api(`/datasets/${id}`, { method: "DELETE" }), onGone);

  if (isPending) return <Loading what="Loading the dataset" />;
  if (error) return <ErrorNote error={error} retry={refetch} />;
  const editable = admin && !data.read_only;
  const shown = data.cases.filter(
    (c) => (!category || c.category === category) && (!review || c.review_status === review) && `${c.key} ${c.question}`.toLowerCase().includes(query.toLowerCase()),
  );
  const problems = check.data?.filter((r) => r.problems.length) ?? [];

  return (
    <Card>
      <CardHeader title={data.name} note={`Version ${data.version}${data.read_only ? " · read-only, duplicate it to make changes" : ""}`}>
        {(["json", "csv"] as const).map((f) => (
          <Button key={f} asChild>
            <a href={`${API_URL}/api/datasets/${id}/export?format=${f}`}>
              <Download /> {f.toUpperCase()}
            </a>
          </Button>
        ))}
        {admin && (
          <>
            <Button disabled={check.isPending} onClick={() => check.mutate(undefined)}>
              <ShieldCheck /> {check.isPending ? "Checking…" : "Check quotes"}
            </Button>
            <Button onClick={() => setModal({ kind: "duplicate" })}>
              <Copy /> Duplicate
            </Button>
          </>
        )}
        {editable && (
          <>
            <Button onClick={() => setModal({ kind: "import" })}>
              <Upload /> Import
            </Button>
            <Button variant="primary" onClick={() => setModal({ kind: "new" })}>
              <Plus /> Add case
            </Button>
            <ConfirmButton confirm="Delete dataset?" onConfirm={() => remove.mutate(undefined)}>
              Delete
            </ConfirmButton>
          </>
        )}
      </CardHeader>
      <div className="space-y-3 border-b border-line p-4 text-sm">
        {data.description && <p className="max-w-prose text-muted">{data.description}</p>}
        <div className="flex flex-wrap gap-2">
          {REVIEW.map((r) => (
            <span key={r} className="inline-flex items-center gap-1.5">
              <Status value={r} /> <span className="font-mono text-xs">{data.review_counts[r] ?? 0}</span>
            </span>
          ))}
        </div>
        <p className="text-xs text-muted">Source checked means the quote is on the page. Only a person can mark a case as human reviewed.</p>
        {message && <p role="status">{message}</p>}
        {problems.length > 0 && (
          <ul className="list-disc space-y-1 pl-5 text-xs text-bad">
            {problems.map((p) => (
              <li key={p.key}>
                {p.key}: {p.problems.join("; ")}
              </li>
            ))}
          </ul>
        )}
        <ErrorNote error={check.error ?? remove.error ?? removeCase.error} />
        <div className="flex flex-wrap gap-2">
          <Input aria-label="Search cases" type="search" placeholder="Search questions" className="w-52" value={query} onChange={(e) => setQuery(e.target.value)} />
          <Select aria-label="Category" className="w-auto" value={category} onChange={(e) => setCategory(e.target.value)}>
            <option value="">All categories</option>
            {CATEGORIES.map((c) => (
              <option key={c} value={c}>
                {label(c)}
              </option>
            ))}
          </Select>
          <Select aria-label="Review state" className="w-auto" value={review} onChange={(e) => setReview(e.target.value)}>
            <option value="">Any review state</option>
            {REVIEW.map((r) => (
              <option key={r} value={r}>
                {label(r)}
              </option>
            ))}
          </Select>
        </div>
      </div>
      {shown.length === 0 ? (
        <Empty title={data.cases.length ? "No cases match" : "No cases yet"}>{!data.cases.length && editable && "Add a case or import a JSON or CSV file."}</Empty>
      ) : (
        <div className="overflow-x-auto">
          <table className="data-table">
            <thead>
              <tr>
                <th>Question</th>
                <th>Category</th>
                <th>Review</th>
                <th>
                  <span className="sr-only">Actions</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {shown.map((c) => (
                <tr key={c.id}>
                  <td className="min-w-64">
                    <button type="button" className="cursor-pointer text-left hover:text-accent hover:underline" onClick={() => setModal({ kind: "view", item: c })}>
                      {c.question}
                    </button>
                    <p className="font-mono text-xs text-muted">{c.key}</p>
                  </td>
                  <td className="whitespace-nowrap">{label(c.category)}</td>
                  <td>
                    <Status value={c.review_status} />
                  </td>
                  <td>
                    <div className="flex justify-end gap-1.5">
                      <Button onClick={() => setModal({ kind: "view", item: c })}>{admin ? "Review" : "View"}</Button>
                      {editable && (
                        <>
                          <Button aria-label={`Edit ${c.key}`} onClick={() => setModal({ kind: "edit", item: c })}>
                            <Pencil />
                          </Button>
                          <ConfirmButton aria-label={`Delete ${c.key}`} confirm="Delete?" onConfirm={() => removeCase.mutate(c.id)}>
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
      <Dialog
        open={modal !== null}
        onClose={close}
        title={{ import: "Import cases", duplicate: "Duplicate dataset", new: "New case", edit: "Edit case", view: "Case" }[modal?.kind ?? "view"]}
      >
        {modal?.kind === "import" && (
          <ImportForm
            id={id}
            onDone={(counts) => {
              setMessage(`Import finished: ${Object.entries(counts).map(([k, n]) => `${n} ${k}`).join(", ")}.`);
              close();
            }}
          />
        )}
        {modal?.kind === "duplicate" && (
          <NameForm initial={`${data.name} copy`} action="Duplicate" onSubmit={duplicate.mutate} pending={duplicate.isPending} error={duplicate.error} />
        )}
        {modal?.kind === "new" && <CaseForm datasetId={id} initial={null} onDone={close} />}
        {modal?.kind === "edit" && <CaseForm datasetId={id} initial={modal.item} onDone={close} />}
        {modal?.kind === "view" && <CaseView datasetId={id} item={modal.item} admin={admin} onDone={close} />}
      </Dialog>
    </Card>
  );
}

export function Datasets() {
  const router = useRouter();
  const params = useSearchParams();
  const admin = useSettings().data?.is_admin ?? false;
  const { data, error, isPending, refetch } = useApi<Dataset[]>("/datasets");
  const [creating, setCreating] = useState(false);
  const open = (id: string) => router.replace(id ? `/datasets?id=${id}` : "/datasets", { scroll: false });
  const create = useAction((v: { name: string; description: string }) => api<Dataset>("/datasets", { method: "POST", json: v }), (d) => {
    setCreating(false);
    open(d.id);
  });
  const selected = params.get("id") ?? data?.[0]?.id;

  return (
    <>
      <PageHeader title="Evaluation datasets" note="Questions, expected answers and the pages that prove them.">
        {admin && (
          <Button variant="primary" size="md" onClick={() => setCreating(true)}>
            <Plus /> New dataset
          </Button>
        )}
      </PageHeader>
      {isPending ? (
        <Loading what="Loading datasets" />
      ) : error ? (
        <ErrorNote error={error} retry={refetch} />
      ) : !data.length ? (
        <Card>
          <Empty title="No datasets yet">{admin ? "Create one, then add or import cases." : "Add the admin key in Settings to create one."}</Empty>
        </Card>
      ) : (
        <div className="grid items-start gap-4 xl:grid-cols-[15rem_1fr]">
          <Card>
            <ul className="divide-y divide-line">
              {data.map((d) => (
                <li key={d.id}>
                  <button
                    type="button"
                    aria-current={d.id === selected || undefined}
                    className={cn("w-full cursor-pointer px-4 py-2.5 text-left text-sm hover:bg-sunken", d.id === selected && "bg-accent/10")}
                    onClick={() => open(d.id)}
                  >
                    <span className="block font-medium">{d.name}</span>
                    <span className="text-xs text-muted">
                      {d.case_count} cases{d.read_only && " · read-only"}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </Card>
          {selected && <Detail key={selected} id={selected} admin={admin} onOpen={open} onGone={() => open("")} />}
        </div>
      )}
      <Dialog open={creating} onClose={() => setCreating(false)} title="New dataset">
        <NameForm action="Create" onSubmit={create.mutate} pending={create.isPending} error={create.error} />
      </Dialog>
    </>
  );
}
