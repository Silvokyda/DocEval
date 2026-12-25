"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useState, type FormEvent } from "react";
import { PageHeader } from "@/components/app-shell";
import { AnswerView, HitCard } from "@/components/evidence";
import { PdfDialog, type PageTarget } from "@/components/pdf-viewer";
import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { Badge, Empty, ErrorNote, Loading, Status } from "@/components/ui/feedback";
import { Field, Input, Select, Textarea } from "@/components/ui/fields";
import { CATEGORIES, FAILURES, api, useAction, useApi, useSettings, type Answer, type Experiment, type ResultDetail, type ResultRow, type Retrieval } from "@/lib/api";
import { label, when } from "@/lib/format";
import { cn } from "@/lib/utils";

const HELP: Record<string, string> = {
  retrieval_miss: "No page with the evidence was retrieved.",
  incorrect_ranking: "The evidence was found but ranked too low to be used.",
  insufficient_context: "Only part of the needed evidence was retrieved.",
  incorrect_answer: "The evidence was there but the answer does not match the expected one.",
  invalid_citation: "The answer cites a source that was not provided, or no valid source.",
  unsupported_claim: "The answer is not supported by what it cites.",
  incorrect_abstention: "The system declined an answerable question, or answered one it should have declined.",
  provider_error: "The model call failed.",
};

function ReviewForm({ result }: { result: ResultDetail }) {
  const [override, setOverride] = useState(result.failure_override ?? "");
  const [notes, setNotes] = useState(result.review_notes);
  const [reviewer, setReviewer] = useState(result.reviewed_by ?? "");
  const save = useAction((json: object) => api(`/results/${result.id}/review`, { method: "PUT", json }));
  const submit = (e: FormEvent) => {
    e.preventDefault();
    save.mutate({ failure_override: override || null, notes, reviewer });
  };
  return (
    <Card>
      <CardHeader title="Human review" note={result.reviewed_at ? `Last saved by ${result.reviewed_by}, ${when(result.reviewed_at)}` : "Not reviewed yet"} />
      <form onSubmit={submit} className="space-y-3 p-4">
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Classification">
            <Select value={override} onChange={(e) => setOverride(e.target.value)}>
              <option value="">Keep automatic ({result.failure ? label(result.failure) : "No failure"})</option>
              <option value="none">Not a failure</option>
              {FAILURES.map((f) => (
                <option key={f} value={f}>
                  {label(f)}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Your name">
            <Input required maxLength={200} value={reviewer} onChange={(e) => setReviewer(e.target.value)} />
          </Field>
        </div>
        <Field label="Notes">
          <Textarea maxLength={5000} value={notes} onChange={(e) => setNotes(e.target.value)} />
        </Field>
        <ErrorNote error={save.error} />
        <div className="flex items-center gap-3">
          <Button type="submit" variant="primary" disabled={save.isPending}>
            {save.isPending ? "Saving…" : "Save review"}
          </Button>
          {save.isSuccess && <span role="status" className="text-sm text-good">Saved. Failure counts are updated.</span>}
        </div>
      </form>
    </Card>
  );
}

function Detail({ id, admin }: { id: string; admin: boolean }) {
  const { data, error, isPending, refetch } = useApi<ResultDetail>(`/results/${id}`);
  const [target, setTarget] = useState<PageTarget | null>(null);
  if (isPending) return <Loading what="Loading the result" />;
  if (error) return <ErrorNote error={error} retry={refetch} />;
  const failure = data.failure_override ?? data.failure;
  const expected = new Set(data.case.expected_sources.flatMap((s) => s.pages.map((p) => `${s.document}#${p}`)));
  const hits = "hits" in data.retrieval ? (data.retrieval as Retrieval).hits : [];
  const answer = "answer" in data.answer ? (data.answer as Answer) : null;
  const scores = Object.entries(data.scores).filter((entry): entry is [string, number] => typeof entry[1] === "number");
  return (
    <div className="min-w-0 space-y-4">
      <Card>
        <CardHeader title={data.case.question} note={`${data.config_label} · ${data.case.key}`}>
          <Status value={data.case.review_status} />
        </CardHeader>
        <div className="space-y-4 p-4 text-sm">
          <p>
            {failure && failure !== "none" ? (
              <>
                <Badge tone="bad">{label(failure)}</Badge> <span className="text-muted">{HELP[failure]}</span>
              </>
            ) : (
              <Badge tone="good">No failure</Badge>
            )}
            {data.failure_override && <span className="text-muted"> Set by a reviewer.</span>}
          </p>
          <ErrorNote error={data.error ? new Error(data.error) : null} />
          <div className="grid gap-4 md:grid-cols-2">
            <div className="min-w-0">
              <h3 className="mb-1 text-xs font-medium text-muted">Expected</h3>
              <p>{data.case.answerable ? data.case.expected_answer : "The documents do not contain the answer, so the system should decline."}</p>
              {data.case.notes && <p className="mt-2 text-xs text-muted">{data.case.notes}</p>}
              <ul className="mt-2 space-y-2">
                {data.case.expected_sources.map((s, i) => (
                  <li key={i} className="rounded border border-line p-2.5 text-xs">
                    <p className="font-medium">
                      {s.document},{" "}
                      {s.pages.map((p) => (
                        <button
                          key={p}
                          type="button"
                          className="mr-1.5 cursor-pointer text-accent hover:underline disabled:text-muted disabled:no-underline"
                          disabled={!data.documents[s.document]}
                          onClick={() => setTarget({ documentId: data.documents[s.document], document: s.document, page: p, passage: s.evidence })}
                        >
                          p. {p}
                        </button>
                      ))}
                    </p>
                    <p className="mt-1 break-words text-muted">{s.evidence}</p>
                  </li>
                ))}
              </ul>
            </div>
            <div className="min-w-0">
              <h3 className="mb-1 text-xs font-medium text-muted">Actual</h3>
              {answer ? <AnswerView answer={answer} onOpen={setTarget} /> : <p className="text-muted">No answer was generated in this configuration.</p>}
              {answer && !answer.sufficient_evidence && answer.raw_answer && (
                <p className="mt-2 text-xs text-muted">Model output before the check: {answer.raw_answer}</p>
              )}
            </div>
          </div>
          {scores.length > 0 && (
            <details>
              <summary className="cursor-pointer text-accent">Scores</summary>
              <dl className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1 text-xs sm:grid-cols-3">
                {scores.map(([name, v]) => (
                  <div key={name} className="flex justify-between gap-2 border-b border-line py-1">
                    <dt className="text-muted">{label(name)}</dt>
                    <dd className="font-mono tabular-nums">{Number.isInteger(v) ? v : v.toFixed(3)}</dd>
                  </div>
                ))}
              </dl>
            </details>
          )}
        </div>
      </Card>
      {admin && <ReviewForm key={data.id} result={data} />}
      <Card>
        <CardHeader title="Retrieved passages" note="Expected pages are marked." />
        {hits.length ? (
          <ol>
            {hits.map((h) => (
              <HitCard key={h.chunk_id} hit={h} onOpen={setTarget} relevant={expected.has(`${h.document}#${h.page_number}`)} />
            ))}
          </ol>
        ) : (
          <Empty title="Nothing was retrieved" />
        )}
      </Card>
      <PdfDialog target={target} onClose={() => setTarget(null)} />
    </div>
  );
}

export function Failures() {
  const router = useRouter();
  const params = useSearchParams();
  const admin = useSettings().data?.is_admin ?? false;
  const experiments = useApi<Experiment[]>("/experiments");
  const experiment = params.get("experiment") ?? experiments.data?.[0]?.id ?? null;
  const rows = useApi<ResultRow[]>(experiment ? `/experiments/${experiment}/results` : null);
  const [filters, setFilters] = useState({ config: "", failure: "any", category: "", review: "", query: "" });
  const set = (patch: Partial<typeof filters>) => setFilters({ ...filters, ...patch });
  const go = (id: string, result?: string) => router.replace(`/failures?experiment=${id}${result ? `&result=${result}` : ""}`, { scroll: false });

  const configs = [...new Map((rows.data ?? []).map((r) => [r.config_id, r.config_label])).entries()];
  const failed = (r: ResultRow) => r.failure !== null && r.failure !== "none";
  const shown = (rows.data ?? []).filter(
    (r) =>
      (!filters.config || r.config_id === filters.config) &&
      (!filters.category || r.category === filters.category) &&
      (filters.failure === "" || (filters.failure === "any" ? failed(r) : filters.failure === "none" ? !failed(r) : r.failure === filters.failure)) &&
      (!filters.review || r.reviewed === (filters.review === "yes")) &&
      `${r.question} ${r.case_key}`.toLowerCase().includes(filters.query.toLowerCase()),
  );
  const selected = params.get("result") ?? shown[0]?.id;

  if (experiments.isPending) return <Loading what="Loading experiments" />;
  return (
    <>
      <PageHeader title="Failure explorer" note="See what was asked, what was retrieved and why the result counted as a failure." />
      {experiments.error ? (
        <ErrorNote error={experiments.error} retry={experiments.refetch} />
      ) : !experiments.data.length ? (
        <Card>
          <Empty title="No experiments yet">Failures appear here after a run.</Empty>
        </Card>
      ) : (
        <>
          <Card className="mb-4 grid grid-cols-2 gap-3 p-4 md:grid-cols-3 xl:grid-cols-6">
            <Field label="Experiment">
              <Select
                value={experiment ?? ""}
                onChange={(e) => {
                  set({ config: "" });
                  go(e.target.value);
                }}
              >
                {experiments.data.map((e) => (
                  <option key={e.id} value={e.id}>
                    {e.name}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="Configuration">
              <Select value={filters.config} onChange={(e) => set({ config: e.target.value })}>
                <option value="">All</option>
                {configs.map(([id, name]) => (
                  <option key={id} value={id}>
                    {name}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="Failure">
              <Select value={filters.failure} onChange={(e) => set({ failure: e.target.value })}>
                <option value="any">Any failure</option>
                <option value="">All results</option>
                <option value="none">No failure</option>
                {FAILURES.map((f) => (
                  <option key={f} value={f}>
                    {label(f)}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="Question category">
              <Select value={filters.category} onChange={(e) => set({ category: e.target.value })}>
                <option value="">All</option>
                {CATEGORIES.map((c) => (
                  <option key={c} value={c}>
                    {label(c)}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="Human review">
              <Select value={filters.review} onChange={(e) => set({ review: e.target.value })}>
                <option value="">All</option>
                <option value="yes">Reviewed</option>
                <option value="no">Not reviewed</option>
              </Select>
            </Field>
            <Field label="Search">
              <Input type="search" value={filters.query} onChange={(e) => set({ query: e.target.value })} />
            </Field>
          </Card>
          {rows.isPending ? (
            <Loading what="Loading results" />
          ) : rows.error ? (
            <ErrorNote error={rows.error} retry={rows.refetch} />
          ) : (
            <div className="grid items-start gap-4 lg:grid-cols-[20rem_1fr]">
              <Card>
                <CardHeader title={`${shown.length} of ${rows.data.length} results`} />
                {shown.length ? (
                  <ul className="max-h-72 divide-y divide-line overflow-y-auto lg:max-h-[75dvh]">
                    {shown.map((r) => (
                      <li key={r.id}>
                        <button
                          type="button"
                          aria-current={r.id === selected || undefined}
                          className={cn("w-full cursor-pointer space-y-1 px-4 py-2.5 text-left hover:bg-sunken", r.id === selected && "bg-accent/10")}
                          onClick={() => go(experiment!, r.id)}
                        >
                          <span className="line-clamp-2 text-sm">{r.question}</span>
                          <span className="flex flex-wrap items-center gap-1.5 text-xs text-muted">
                            <Badge tone={failed(r) ? "bad" : "good"}>{failed(r) ? label(r.failure!) : "No failure"}</Badge>
                            {r.config_label}
                            {r.reviewed && <Badge tone="info">Reviewed</Badge>}
                          </span>
                        </button>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <Empty title="No results match">Change the filters to see more.</Empty>
                )}
              </Card>
              {selected ? <Detail key={selected} id={selected} admin={admin} /> : null}
            </div>
          )}
        </>
      )}
    </>
  );
}
