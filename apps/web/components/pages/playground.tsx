"use client";

import { Search } from "lucide-react";
import { useMutation } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { PageHeader } from "@/components/app-shell";
import { DocumentPicker } from "@/components/document-picker";
import { HitCard } from "@/components/evidence";
import { PdfDialog, type PageTarget } from "@/components/pdf-viewer";
import { RetrievalFields, STRATEGIES } from "@/components/retrieval-fields";
import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { Empty, ErrorNote, Loading } from "@/components/ui/feedback";
import { Check, Field, Input } from "@/components/ui/fields";
import { api, defaultRetrieval, useSettings, type Retrieval, type RetrievalConfig, type Settings, type Strategy } from "@/lib/api";
import { label, ms } from "@/lib/format";

function Form({ settings }: { settings: Settings }) {
  const [question, setQuestion] = useState("");
  const [chosen, setChosen] = useState<Strategy[]>(["keyword", "semantic", "hybrid"]);
  // The strategy comes from the checkboxes; hybrid_rerank here keeps every setting visible.
  const [config, setConfig] = useState<RetrievalConfig>({ ...defaultRetrieval(settings.defaults), strategy: "hybrid_rerank" });
  const [documents, setDocuments] = useState<string[]>([]);
  const [target, setTarget] = useState<PageTarget | null>(null);
  const search = useMutation<Retrieval[], Error>({
    mutationFn: () =>
      api("/retrieve", {
        method: "POST",
        json: { question, configs: chosen.map((strategy) => ({ ...config, strategy })), document_ids: documents.length ? documents : null },
      }),
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    search.mutate();
  };
  return (
    <>
      <Card className="mb-4">
        <form onSubmit={submit} className="space-y-3 p-4">
          <div className="flex items-end gap-2">
            <Field label="Question" className="flex-1">
              <Input required minLength={3} maxLength={2000} value={question} onChange={(e) => setQuestion(e.target.value)} placeholder="What does the document say about…" />
            </Field>
            <Button type="submit" variant="primary" size="md" disabled={search.isPending || !chosen.length}>
              <Search /> {search.isPending ? "Searching…" : "Compare"}
            </Button>
          </div>
          <fieldset className="flex flex-wrap gap-x-4 gap-y-2">
            <legend className="mb-1 text-xs font-medium text-muted">Strategies</legend>
            {(Object.keys(STRATEGIES) as Strategy[]).map((s) => (
              <Check
                key={s}
                label={STRATEGIES[s]}
                checked={chosen.includes(s)}
                onChange={(e) => setChosen((Object.keys(STRATEGIES) as Strategy[]).filter((x) => (x === s ? e.target.checked : chosen.includes(x))))}
              />
            ))}
          </fieldset>
          {!chosen.length && <p className="text-sm text-bad">Choose at least one strategy.</p>}
          <details>
            <summary className="cursor-pointer text-sm text-accent">Settings and document filter</summary>
            <div className="mt-3 space-y-3">
              <RetrievalFields hideStrategy value={config} onChange={setConfig} options={settings.options} />
              <DocumentPicker value={documents} onChange={setDocuments} />
            </div>
          </details>
          <ErrorNote error={search.error} />
        </form>
      </Card>
      {search.isPending && <Loading what="Searching. The first search after a restart also loads the models" />}
      {search.data && !search.isPending && (
        <div className="grid gap-4 md:grid-cols-2 2xl:grid-cols-4">
          {search.data.map((r) => (
            <Card key={r.strategy}>
              <CardHeader
                title={STRATEGIES[r.strategy]}
                note={Object.entries(r.timings_ms)
                  .map(([name, t]) => `${label(name)} ${ms(t)}`)
                  .join(" · ")}
              />
              {r.hits.length ? (
                <ol>
                  {r.hits.map((h) => (
                    <HitCard key={h.chunk_id} hit={h} onOpen={setTarget} />
                  ))}
                </ol>
              ) : (
                <Empty title="Nothing found">Try a lower minimum score or a different strategy.</Empty>
              )}
            </Card>
          ))}
        </div>
      )}
      {!search.data && !search.isPending && !search.error && (
        <Card>
          <Empty title="Ask a question to compare strategies">Results show the passage, its page, the scores behind its rank and how long each step took.</Empty>
        </Card>
      )}
      <PdfDialog target={target} onClose={() => setTarget(null)} />
    </>
  );
}

export function Playground() {
  const { data, error, refetch } = useSettings();
  return (
    <>
      <PageHeader title="Retrieval playground" note="Run one question through several strategies. Scores are only comparable within a strategy." />
      {data ? <Form settings={data} /> : error ? <ErrorNote error={error} retry={refetch} /> : <Loading />}
    </>
  );
}
