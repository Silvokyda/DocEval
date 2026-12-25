"use client";

import { Copy, Download, Plus, Trash2 } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState, type FormEvent, type ReactNode } from "react";
import { PageHeader } from "@/components/app-shell";
import { CompareChart, MAX_SERIES } from "@/components/charts";
import { ModelSelect, NumberInput, RetrievalFields, STRATEGIES } from "@/components/retrieval-fields";
import { Button, ConfirmButton } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Badge, Empty, ErrorNote, Loading, Status } from "@/components/ui/feedback";
import { Check, Field, Input, Select } from "@/components/ui/fields";
import {
  API_URL,
  api,
  defaultRetrieval,
  hasMetrics,
  isActive,
  useAction,
  useApi,
  useSettings,
  type Dataset,
  type Experiment,
  type ExperimentDetail,
  type Metrics,
  type Paired,
  type RunConfig,
  type Settings,
  type Strategy,
} from "@/lib/api";
import { label, modelName, ms, pct, usd, when } from "@/lib/format";
import { cn } from "@/lib/utils";

type Draft = RunConfig & { id: number; label: string };

function ExperimentForm({ settings, datasets, onDone }: { settings: Settings; datasets: Dataset[]; onDone: (id: string) => void }) {
  const { defaults, options, ceilings } = settings;
  const make = (id: number, strategy: Strategy, name: string): Draft => ({
    id,
    label: name,
    retrieval: { ...defaultRetrieval(defaults), strategy },
    generation_model: defaults.generation_model,
    prompt_version: defaults.prompt_version,
    judge_model: null,
    use_cache: true,
  });
  const [name, setName] = useState("");
  const [dataset, setDataset] = useState(datasets[0]?.id ?? "");
  const [configs, setConfigs] = useState<Draft[]>(() => (["keyword", "semantic", "hybrid"] as Strategy[]).map((s, i) => make(i, s, STRATEGIES[s])));
  const [skip, setSkip] = useState(false);
  const [limits, setLimits] = useState({
    concurrency: defaults.experiment_concurrency,
    max_tokens: defaults.experiment_max_tokens,
    max_cost_usd: defaults.experiment_max_cost_usd,
  });
  const run = useAction((json: object) => api<Experiment>("/experiments", { method: "POST", json }), (e) => onDone(e.id));
  const set = (id: number, patch: Partial<Draft>) => setConfigs(configs.map((c) => (c.id === id ? { ...c, ...patch } : c)));
  const add = (from?: Draft) => {
    const id = Math.max(-1, ...configs.map((c) => c.id)) + 1;
    setConfigs([...configs, from ? { ...from, id, label: `${from.label} copy` } : make(id, defaults.strategy, `Configuration ${id + 1}`)]);
  };
  const repeated = new Set(configs.map((c) => c.label.trim())).size !== configs.length;
  const cases = datasets.find((d) => d.id === dataset)?.case_count ?? 0;

  const submit = (e: FormEvent) => {
    e.preventDefault();
    run.mutate({
      name,
      dataset_id: dataset,
      skip_unreviewed: skip,
      ...limits,
      configs: configs.map((c) => ({
        label: c.label.trim(),
        retrieval: c.retrieval,
        generation_model: c.generation_model,
        prompt_version: c.prompt_version,
        judge_model: c.judge_model,
        use_cache: c.use_cache,
      })),
    });
  };

  return (
    <form onSubmit={submit} className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Name">
          <Input required maxLength={200} value={name} onChange={(e) => setName(e.target.value)} />
        </Field>
        <Field label="Dataset">
          <Select required value={dataset} onChange={(e) => setDataset(e.target.value)}>
            {datasets.map((d) => (
              <option key={d.id} value={d.id}>
                {d.name} ({d.case_count})
              </option>
            ))}
          </Select>
        </Field>
      </div>
      <Check label="Skip cases nobody has checked" checked={skip} onChange={(e) => setSkip(e.target.checked)} />
      <div className="space-y-3">
        {configs.map((c, i) => {
          const llm = !["none", "local:extractive"].includes(c.generation_model);
          return (
            <fieldset key={c.id} className="space-y-3 rounded border border-line p-3">
              <legend className="px-1 text-xs font-medium text-muted">
                Configuration {i + 1}
                {i === 0 && " (baseline)"}
              </legend>
              <div className="flex items-end gap-2">
                <Field label="Label" className="flex-1">
                  <Input required maxLength={200} value={c.label} onChange={(e) => set(c.id, { label: e.target.value })} />
                </Field>
                <Button size="md" aria-label={`Copy ${c.label}`} disabled={configs.length >= 12} onClick={() => add(c)}>
                  <Copy />
                </Button>
                <Button size="md" aria-label={`Remove ${c.label}`} disabled={configs.length === 1} onClick={() => setConfigs(configs.filter((x) => x.id !== c.id))}>
                  <Trash2 />
                </Button>
              </div>
              <RetrievalFields value={c.retrieval} onChange={(retrieval) => set(c.id, { retrieval })} options={options} />
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
                <Field label="Answer model">
                  <ModelSelect value={c.generation_model} onValue={(generation_model) => set(c.id, { generation_model })} options={["none", ...options.generation_models]} />
                </Field>
                {llm && (
                  <Field label="Prompt">
                    <Select value={c.prompt_version} onChange={(e) => set(c.id, { prompt_version: e.target.value })}>
                      {Object.keys(options.prompts).map((p) => (
                        <option key={p}>{p}</option>
                      ))}
                    </Select>
                  </Field>
                )}
                {c.generation_model !== "none" && (
                  <Field label="Judge model">
                    <ModelSelect
                      empty="No judge"
                      value={c.judge_model ?? ""}
                      onValue={(v) => set(c.id, { judge_model: v || null })}
                      options={options.generation_models.filter((m) => m !== "local:extractive")}
                    />
                  </Field>
                )}
              </div>
              {llm && <Check label="Reuse cached answers for identical inputs" checked={c.use_cache} onChange={(e) => set(c.id, { use_cache: e.target.checked })} />}
            </fieldset>
          );
        })}
        <Button disabled={configs.length >= 12} onClick={() => add()}>
          <Plus /> Add configuration
        </Button>
      </div>
      <div className="grid gap-3 sm:grid-cols-3">
        <Field label="Concurrency" hint={`At most ${ceilings.concurrency}. Use 1 for clean latency.`}>
          <NumberInput value={limits.concurrency} onValue={(concurrency) => setLimits({ ...limits, concurrency })} min={1} max={ceilings.concurrency} />
        </Field>
        <Field label="Token limit" hint={`At most ${ceilings.max_tokens.toLocaleString("en")}`}>
          <NumberInput value={limits.max_tokens} onValue={(max_tokens) => setLimits({ ...limits, max_tokens })} min={1} max={ceilings.max_tokens} />
        </Field>
        <Field label="Cost limit (USD)" hint={`At most $${ceilings.max_cost_usd.toFixed(2)}`}>
          <NumberInput value={limits.max_cost_usd} onValue={(max_cost_usd) => setLimits({ ...limits, max_cost_usd })} min={0} max={ceilings.max_cost_usd} step="any" />
        </Field>
      </div>
      {repeated && <ErrorNote error={new Error("Each configuration needs a different label.")} />}
      <ErrorNote error={run.error} />
      <Button type="submit" variant="primary" size="md" disabled={run.isPending || repeated || !dataset}>
        {run.isPending ? "Starting…" : `Run ${cases * configs.length} results`}
      </Button>
    </form>
  );
}

const QUALITY: [string, string][] = [
  ["Recall@K", "recall_at_k"],
  ["Precision@K", "precision_at_k"],
  ["MRR", "mrr"],
  ["nDCG@K", "ndcg_at_k"],
  ["Answer correct", "answer_correct"],
  ["Abstention correct", "abstention_correct"],
  ["Citation precision", "citation_precision"],
  ["Citation recall", "citation_recall"],
  ["Quote verified", "quote_verified"],
];
const OPERATIONS: [string, (m: Metrics) => string][] = [
  ["Retrieval P50", (m) => ms(m.latency_ms.retrieval.p50)],
  ["Retrieval P95", (m) => ms(m.latency_ms.retrieval.p95)],
  ["End to end mean", (m) => ms(m.latency_ms.end_to_end.mean)],
  ["End to end P95", (m) => ms(m.latency_ms.end_to_end.p95)],
  ["Tokens in / out", (m) => `${m.input_tokens.toLocaleString("en")} / ${m.output_tokens.toLocaleString("en")}`],
  ["Estimated cost", (m) => usd(m.estimated_cost_usd)],
  ["Error rate", (m) => pct(m.error_rate)],
];
const CHART = ["Recall@K", "MRR", "Answer correct", "Citation precision"];

function Section({ name, span }: { name: string; span: number }) {
  return (
    <tr>
      <th scope="rowgroup" colSpan={span} className="bg-sunken">
        {name}
      </th>
    </tr>
  );
}

function Interval({ value }: { value: Paired | null }) {
  if (!value) return <td className="num">n/a</td>;
  const pp = (v: number) => `${v > 0 ? "+" : ""}${(v * 100).toFixed(1)}`;
  return (
    <td>
      <span className="font-mono text-xs tabular-nums">
        {pp(value.difference)} pp ({pp(value.ci_low)} to {pp(value.ci_high)})
      </span>{" "}
      <Badge tone={value.conclusive ? "info" : "plain"}>{value.conclusive ? "Clear difference" : "Inconclusive"}</Badge>
    </td>
  );
}

function Results({ data }: { data: ExperimentDetail }) {
  const configs = data.configs.flatMap((c) => (hasMetrics(c.metrics) ? [{ ...c, metrics: c.metrics }] : []));
  const [hidden, setHidden] = useState<string[]>([]);
  if (!configs.length) return <Empty title={isActive(data.status) ? "Results appear when the run finishes" : "This run produced no results"} />;
  const shown = configs.filter((c) => !hidden.includes(c.id));
  const row = (name: string, cell: (c: (typeof configs)[number]) => ReactNode) => (
    <tr key={name}>
      <th scope="row" className="font-normal!">{name}</th>
      {shown.map((c) => (
        <td key={c.id} className="num">
          {cell(c)}
        </td>
      ))}
    </tr>
  );
  const judged = ["correctness", "groundedness"].filter((j) => configs.some((c) => c.metrics.judged[j]));
  const categories = [...new Set(configs.flatMap((c) => Object.keys(c.metrics.by_category)))].sort();
  const failures = [...new Set(configs.flatMap((c) => Object.keys(c.metrics.failures)))].sort();
  const chart = QUALITY.filter(([name, key]) => CHART.includes(name) && configs.some((c) => c.metrics.deterministic[key]?.mean != null)).map(([metric, key]) => ({
    metric,
    ...Object.fromEntries(configs.map((c) => [c.label, c.metrics.deterministic[key]?.mean ?? null])),
  }));
  return (
    <>
      <div className="border-b border-line p-4">
        <CompareChart rows={chart} series={configs.map((c) => c.label)} />
        {configs.length > MAX_SERIES && <p className="mt-2 text-xs text-muted">The chart shows the first {MAX_SERIES} configurations. The table has all of them.</p>}
      </div>
      {configs.length > 1 && (
        <fieldset className="flex flex-wrap gap-x-4 gap-y-1.5 border-b border-line px-4 py-3">
          <legend className="sr-only">Columns in the table</legend>
          {configs.map((c) => (
            <Check
              key={c.id}
              label={c.label}
              checked={!hidden.includes(c.id)}
              disabled={shown.length === 1 && !hidden.includes(c.id)}
              onChange={(e) => setHidden(e.target.checked ? hidden.filter((h) => h !== c.id) : [...hidden, c.id])}
            />
          ))}
        </fieldset>
      )}
      <div className="overflow-x-auto">
        <table className="data-table">
          <thead>
            <tr>
              <th>Metric</th>
              {shown.map((c) => (
                <th key={c.id} className="text-right!">
                  {c.label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            <Section name="Quality, mean and number of questions" span={shown.length + 1} />
            {QUALITY.map(([name, key]) =>
              row(name, ({ metrics }) => {
                const m = metrics.deterministic[key];
                return m?.mean == null ? "n/a" : (
                  <>
                    {pct(m.mean)} <span className="text-muted">({m.n})</span>
                  </>
                );
              }),
            )}
            {judged.length > 0 && <Section name="Scored by a judge model" span={shown.length + 1} />}
            {judged.map((j) => row(label(j), (c) => pct(c.metrics.judged[j]?.mean)))}
            <Section name="Operations, uncached calls only for latency" span={shown.length + 1} />
            {OPERATIONS.map(([name, get]) => row(name, (c) => get(c.metrics)))}
            {categories.length > 0 && <Section name="Answer correct by category" span={shown.length + 1} />}
            {categories.map((k) =>
              row(label(k), (c) => {
                const m = c.metrics.by_category[k];
                return m ? (
                  <>
                    {pct(m.mean)} <span className="text-muted">({m.n})</span>
                  </>
                ) : "n/a";
              }),
            )}
            {failures.length > 0 && <Section name="Failures" span={shown.length + 1} />}
            {failures.map((f) => row(label(f), (c) => c.metrics.failures[f] ?? 0))}
          </tbody>
        </table>
      </div>
      {data.comparisons.length > 0 && (
        <div className="border-t border-line">
          <div className="px-4 pt-3">
            <h3 className="text-sm font-semibold">Difference from {data.comparisons[0].baseline}</h3>
            <p className="text-xs text-muted">Same questions, with a 95% bootstrap interval. If the interval includes zero, this dataset cannot tell the two apart.</p>
          </div>
          <div className="overflow-x-auto">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Configuration</th>
                  <th>Recall@K</th>
                  <th>Answer correct</th>
                </tr>
              </thead>
              <tbody>
                {data.comparisons.map((c) => (
                  <tr key={c.config_id}>
                    <td>{c.config}</td>
                    <Interval value={c.recall_at_k} />
                    <Interval value={c.answer_correct} />
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </>
  );
}

function Detail({ id, admin, onGone }: { id: string; admin: boolean; onGone: () => void }) {
  const { data, error, isPending, refetch } = useApi<ExperimentDetail>(`/experiments/${id}`, (d) => (d && isActive(d.status) ? 1500 : false));
  const post = useAction((action: "cancel" | "retry") => api(`/experiments/${id}/${action}`, { method: "POST" }));
  const remove = useAction(() => api(`/experiments/${id}`, { method: "DELETE" }), onGone);
  if (isPending) return <Loading what="Loading the experiment" />;
  if (error) return <ErrorNote error={error} retry={refetch} />;
  const active = isActive(data.status);
  return (
    <Card>
      <CardHeader title={data.name} note={`${data.dataset_name}, version ${data.dataset_version} · ${data.case_count} questions · ${when(data.created_at)}`}>
        <Status value={data.status} />
        {!active && (
          <>
            <Button asChild>
              <Link href={`/failures?experiment=${id}`}>Failures</Link>
            </Button>
            {(["md", "json"] as const).map((f) => (
              <Button key={f} asChild>
                <a href={`${API_URL}/api/experiments/${id}/report?format=${f}`}>
                  <Download /> {f === "md" ? "Report" : "JSON"}
                </a>
              </Button>
            ))}
          </>
        )}
        {admin && active && (
          <Button disabled={post.isPending} onClick={() => post.mutate("cancel")}>
            Cancel
          </Button>
        )}
        {admin && !active && data.status !== "completed" && (
          <Button disabled={post.isPending} onClick={() => post.mutate("retry")}>
            Resume
          </Button>
        )}
        {admin && !active && (
          <ConfirmButton confirm="Delete run?" aria-label="Delete experiment" onConfirm={() => remove.mutate(undefined)}>
            <Trash2 />
          </ConfirmButton>
        )}
      </CardHeader>
      <div className="space-y-2 border-b border-line px-4 py-3 text-sm empty:hidden">
        {(active || data.completed_count < data.total_count) && (
          <div>
            <progress className="h-2 w-full accent-accent" aria-label="Progress" value={data.completed_count} max={data.total_count} />
            <p className="text-xs text-muted">
              {data.completed_count} of {data.total_count} results
            </p>
          </div>
        )}
        <ErrorNote error={data.error ? new Error(data.error) : (post.error ?? remove.error)} />
        <details>
          <summary className="cursor-pointer text-accent">Configurations and limits</summary>
          <ul className="mt-2 space-y-1 text-xs">
            {data.configs.map(({ id: key, label: name, config: c }) => (
              <li key={key}>
                <span className="font-medium">{name}</span>: {STRATEGIES[c.retrieval.strategy]}, top {c.retrieval.top_k}, chunks {c.retrieval.chunk_size}/{c.retrieval.chunk_overlap},{" "}
                {modelName(c.generation_model)}
                {!["none", "local:extractive"].includes(c.generation_model) && `, prompt ${c.prompt_version}`}
                {c.judge_model && `, judge ${modelName(c.judge_model)}`}
              </li>
            ))}
            <li className="text-muted">
              Concurrency {data.limits.concurrency}, at most {data.limits.max_tokens.toLocaleString("en")} tokens and ${data.limits.max_cost_usd.toFixed(2)}
            </li>
          </ul>
        </details>
      </div>
      <Results data={data} />
    </Card>
  );
}

export function Experiments() {
  const router = useRouter();
  const params = useSearchParams();
  const settings = useSettings();
  const admin = settings.data?.is_admin ?? false;
  const datasets = useApi<Dataset[]>("/datasets");
  const { data, error, isPending, refetch } = useApi<Experiment[]>("/experiments", (d) => (d?.some((e) => isActive(e.status)) ? 2000 : false));
  const creating = params.get("new") !== null;
  const go = (query: string) => router.replace(`/experiments${query}`, { scroll: false });
  const selected = params.get("id") ?? data?.[0]?.id;

  return (
    <>
      <PageHeader title="Experiments" note="Run several configurations over the same questions and compare them.">
        {admin && (
          <Button variant="primary" size="md" onClick={() => go("?new=1")}>
            <Plus /> New experiment
          </Button>
        )}
      </PageHeader>
      {isPending ? (
        <Loading what="Loading experiments" />
      ) : error ? (
        <ErrorNote error={error} retry={refetch} />
      ) : !data.length ? (
        <Card>
          <Empty title="No experiments yet">{admin ? "Choose New experiment to compare retrieval strategies." : "Add the admin key in Settings to run one."}</Empty>
        </Card>
      ) : (
        <div className="grid items-start gap-4 xl:grid-cols-[16rem_1fr]">
          <Card className="max-h-64 overflow-y-auto xl:max-h-[80dvh]">
            <ul className="divide-y divide-line">
              {data.map((e) => (
                <li key={e.id}>
                  <button
                    type="button"
                    aria-current={e.id === selected || undefined}
                    className={cn("w-full cursor-pointer space-y-1 px-4 py-2.5 text-left text-sm hover:bg-sunken", e.id === selected && "bg-accent/10")}
                    onClick={() => go(`?id=${e.id}`)}
                  >
                    <span className="block font-medium">{e.name}</span>
                    <span className="flex flex-wrap items-center gap-2 text-xs text-muted">
                      <Status value={e.status} /> {e.configs.length} configs
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </Card>
          {selected && <Detail key={selected} id={selected} admin={admin} onGone={() => go("")} />}
        </div>
      )}
      <Dialog wide open={creating} onClose={() => go("")} title="New experiment">
        {settings.data && !admin ? (
          <Empty title="Admin key needed">
            <Link className="underline" href="/settings">
              Add it in Settings
            </Link>{" "}
            to run experiments.
          </Empty>
        ) : settings.data && datasets.data ? (
          datasets.data.length ? (
            <ExperimentForm settings={settings.data} datasets={datasets.data} onDone={(id) => go(`?id=${id}`)} />
          ) : (
            <Empty title="Create a dataset first" />
          )
        ) : (
          (datasets.error ?? settings.error) ? <ErrorNote error={datasets.error ?? settings.error} /> : <Loading />
        )}
      </Dialog>
    </>
  );
}
