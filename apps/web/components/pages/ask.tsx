"use client";

import { useMutation } from "@tanstack/react-query";
import { Send } from "lucide-react";
import { useState, type FormEvent } from "react";
import { PageHeader } from "@/components/app-shell";
import { DocumentPicker } from "@/components/document-picker";
import { AnswerView, HitCard } from "@/components/evidence";
import { PdfDialog, type PageTarget } from "@/components/pdf-viewer";
import { ModelSelect, RetrievalFields } from "@/components/retrieval-fields";
import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { Empty, ErrorNote, Loading } from "@/components/ui/feedback";
import { Field, Select, Textarea } from "@/components/ui/fields";
import { api, defaultRetrieval, useSettings, type AskResult, type Settings } from "@/lib/api";
import { modelName, ms, usd } from "@/lib/format";

function Form({ settings }: { settings: Settings }) {
  const { defaults, options } = settings;
  const [question, setQuestion] = useState("");
  const [retrieval, setRetrieval] = useState(defaultRetrieval(defaults));
  const [model, setModel] = useState(defaults.generation_model === "none" ? "local:extractive" : defaults.generation_model);
  const [prompt, setPrompt] = useState(defaults.prompt_version);
  const [documents, setDocuments] = useState<string[]>([]);
  const [target, setTarget] = useState<PageTarget | null>(null);
  const ask = useMutation<AskResult, Error>({
    mutationFn: () =>
      api("/ask", {
        method: "POST",
        json: { question, retrieval, generation_model: model, prompt_version: prompt, document_ids: documents.length ? documents : null },
      }),
  });
  const local = model === "local:extractive";
  const submit = (e: FormEvent) => {
    e.preventDefault();
    ask.mutate();
  };
  const result = ask.data;
  return (
    <>
      <Card className="mb-4">
        <form onSubmit={submit} className="space-y-3 p-4">
          <Field label="Question">
            <Textarea required minLength={3} maxLength={2000} value={question} onChange={(e) => setQuestion(e.target.value)} />
          </Field>
          <div className="flex flex-wrap items-end gap-3">
            <Field label="Answer model" className="w-72">
              <ModelSelect value={model} onValue={setModel} options={options.generation_models} />
            </Field>
            {!local && (
              <Field label="Prompt" className="w-36">
                <Select value={prompt} onChange={(e) => setPrompt(e.target.value)}>
                  {Object.keys(options.prompts).map((p) => (
                    <option key={p}>{p}</option>
                  ))}
                </Select>
              </Field>
            )}
            <Button type="submit" variant="primary" size="md" disabled={ask.isPending}>
              <Send /> {ask.isPending ? "Answering…" : "Ask"}
            </Button>
          </div>
          {local && <p className="text-xs text-muted">The baseline returns the best matching sentence from the documents. It does not write answers.</p>}
          <details>
            <summary className="cursor-pointer text-sm text-accent">Retrieval settings and document filter</summary>
            <div className="mt-3 space-y-3">
              <RetrievalFields value={retrieval} onChange={setRetrieval} options={options} />
              <DocumentPicker value={documents} onChange={setDocuments} />
            </div>
          </details>
          <ErrorNote error={ask.error} />
        </form>
      </Card>
      {ask.isPending && <Loading what="Retrieving and answering" />}
      {result && !ask.isPending && (
        <div className="grid items-start gap-4 lg:grid-cols-[3fr_2fr]">
          <Card>
            <CardHeader
              title="Answer"
              note={`${modelName(result.model)} · retrieval ${ms(result.retrieval_ms)} · generation ${ms(result.generation_ms)} · ${result.input_tokens + result.output_tokens} tokens · est. ${usd(result.cost_usd)}`}
            />
            <div className="p-4">
              <AnswerView answer={result} onOpen={setTarget} />
            </div>
          </Card>
          <Card>
            <CardHeader title="Retrieved passages" note="What the model was given, in order." />
            {result.retrieval.hits.length ? (
              <ol>
                {result.retrieval.hits.map((h) => (
                  <HitCard key={h.chunk_id} hit={h} onOpen={setTarget} />
                ))}
              </ol>
            ) : (
              <Empty title="Nothing was retrieved" />
            )}
          </Card>
        </div>
      )}
      {!result && !ask.isPending && !ask.error && (
        <Card>
          <Empty title="No question asked yet">Answers link to the exact page they came from. If the evidence is missing, the system says so.</Empty>
        </Card>
      )}
      <PdfDialog target={target} onClose={() => setTarget(null)} />
    </>
  );
}

export function Ask() {
  const { data, error, refetch } = useSettings();
  return (
    <>
      <PageHeader title="Question answering" note="Ask the documents a question and check every claim against its page." />
      {data ? <Form settings={data} /> : error ? <ErrorNote error={error} retry={refetch} /> : <Loading />}
    </>
  );
}
