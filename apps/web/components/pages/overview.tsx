"use client";

import Link from "next/link";
import { useState } from "react";
import { PageHeader } from "@/components/app-shell";
import { CountBars, TrendChart, type TrendPoint } from "@/components/charts";
import { Card, CardHeader } from "@/components/ui/card";
import { Empty, ErrorNote, Loading, Status } from "@/components/ui/feedback";
import { Select } from "@/components/ui/fields";
import { Button } from "@/components/ui/button";
import { hasMetrics, isActive, useApi, type Experiment, type Overview as Data } from "@/lib/api";
import { label, ms, pct, usd, when } from "@/lib/format";

const TREND = {
  recall_at_k: "Recall@K",
  answer_correct: "Answer correct",
  citation_precision: "Citation precision",
  abstention_correct: "Abstention correct",
};
type TrendMetric = keyof typeof TREND;

const value = (config: Experiment["configs"][number], metric: string) =>
  hasMetrics(config.metrics) ? (config.metrics.deterministic[metric]?.mean ?? null) : null;

function best(experiment: Experiment, metric: string) {
  return experiment.configs.reduce<{ value: number; config: string } | null>((top, c) => {
    const v = value(c, metric);
    return v !== null && (!top || v > top.value) ? { value: v, config: c.label } : top;
  }, null);
}

function Trends({ experiments }: { experiments: Experiment[] }) {
  const [metric, setMetric] = useState<TrendMetric>("recall_at_k");
  const datasets = [...new Set(experiments.map((e) => e.dataset_name))];
  const [chosen, setChosen] = useState("");
  const dataset = datasets.includes(chosen) ? chosen : datasets[0];
  const points: TrendPoint[] = experiments
    .filter((e) => e.dataset_name === dataset && !isActive(e.status))
    .reverse()
    .flatMap((e) => {
      const top = best(e, metric);
      return top ? [{ id: e.id, run: e.name, ...top }] : [];
    });
  return (
    <Card>
      <CardHeader title="Trend by experiment" note="Best configuration in each run, oldest first. Runs may use different models.">
        <Select aria-label="Dataset" className="w-auto max-w-48" value={dataset} onChange={(e) => setChosen(e.target.value)}>
          {datasets.map((d) => (
            <option key={d}>{d}</option>
          ))}
        </Select>
        <Select aria-label="Metric" className="w-auto" value={metric} onChange={(e) => setMetric(e.target.value as TrendMetric)}>
          {Object.entries(TREND).map(([id, name]) => (
            <option key={id} value={id}>
              {name}
            </option>
          ))}
        </Select>
      </CardHeader>
      <div className="p-3">
        {points.length ? <TrendChart points={points} metric={TREND[metric]} /> : <Empty title="No finished run measured this yet" />}
      </div>
    </Card>
  );
}

export function Overview() {
  const { data, error, isPending, refetch } = useApi<Data>("/overview", (d) => (d?.experiments.some((e) => isActive(e.status)) ? 3000 : false));
  if (isPending) return <Loading what="Loading the overview" />;
  if (error) return <ErrorNote error={error} retry={refetch} />;

  const { counts, experiments } = data;
  // The newest finished run that also produced answers, so every headline metric can be filled in.
  const latest = experiments.find((e) => !isActive(e.status) && best(e, "answer_correct")) ?? experiments.find((e) => best(e, "recall_at_k"));
  const failures = Object.entries(data.failures)
    .map(([name, count]) => ({ name: label(name), count }))
    .sort((a, b) => b.count - a.count);

  return (
    <>
      <PageHeader title="Overview" note="Every number here comes from stored experiment results.">
        <Button asChild variant="primary" size="md">
          <Link href="/experiments?new=1">New experiment</Link>
        </Button>
      </PageHeader>

      <dl className="mb-4 grid grid-cols-2 gap-px overflow-hidden rounded-md border border-line bg-line sm:grid-cols-4">
        {[
          ["Documents ready", counts.documents, "/documents"],
          ["Need attention", counts.documents_needing_attention, "/documents"],
          ["Datasets", counts.datasets, "/datasets"],
          ["Experiments", counts.experiments, "/experiments"],
        ].map(([name, count, href]) => (
          <div key={name} className="bg-surface px-4 py-3">
            <dt className="text-xs text-muted">
              <Link className="hover:underline" href={href as string}>
                {name}
              </Link>
            </dt>
            <dd className="mt-0.5 text-xl font-semibold">{count}</dd>
          </div>
        ))}
      </dl>

      {experiments.length === 0 ? (
        <Card>
          <Empty title="No experiments yet">
            Upload documents, create or import a dataset, then run an experiment to see results here.
          </Empty>
        </Card>
      ) : (
        <div className="space-y-4">
          {latest && (
            <Card>
              <CardHeader title={`Latest results: ${latest.name}`} note={`${latest.dataset_name}, ${latest.case_count} questions, ${when(latest.created_at)}`}>
                <Button asChild>
                  <Link href={`/experiments?id=${latest.id}`}>Open</Link>
                </Button>
              </CardHeader>
              <div className="overflow-x-auto">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Configuration</th>
                      {["Recall@K", "Answer correct", "Citation precision", "Mean latency", "Est. cost"].map((h) => (
                        <th key={h} className="num">
                          {h}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {latest.configs.map((c) => (
                      <tr key={c.id}>
                        <td className="font-medium">{c.label}</td>
                        <td className="num">{pct(value(c, "recall_at_k"))}</td>
                        <td className="num">{pct(value(c, "answer_correct"))}</td>
                        <td className="num">{pct(value(c, "citation_precision"))}</td>
                        <td className="num">{hasMetrics(c.metrics) ? ms(c.metrics.latency_ms.end_to_end.mean) : "n/a"}</td>
                        <td className="num">{hasMetrics(c.metrics) ? usd(c.metrics.estimated_cost_usd) : "n/a"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          )}

          <div className="grid gap-4 lg:grid-cols-2">
            <Trends experiments={experiments} />
            <Card>
              <CardHeader title="Failures by category" note={`Across the last ${experiments.length} experiments, all configurations.`}>
                <Button asChild>
                  <Link href="/failures">Explore</Link>
                </Button>
              </CardHeader>
              <div className="p-4">{failures.length ? <CountBars rows={failures} /> : <Empty title="No failures recorded" />}</div>
            </Card>
          </div>

          <Card>
            <CardHeader title="Recent experiments" />
            <div className="overflow-x-auto">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Name</th>
                    <th>Dataset</th>
                    <th>Status</th>
                    <th className="num">Results</th>
                    <th>Created</th>
                  </tr>
                </thead>
                <tbody>
                  {experiments.slice(0, 8).map((e) => (
                    <tr key={e.id}>
                      <td>
                        <Link className="font-medium text-accent hover:underline" href={`/experiments?id=${e.id}`}>
                          {e.name}
                        </Link>
                      </td>
                      <td>{e.dataset_name}</td>
                      <td>
                        <Status value={e.status} />
                      </td>
                      <td className="num">
                        {e.completed_count}/{e.total_count}
                      </td>
                      <td className="whitespace-nowrap text-muted">{when(e.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </div>
      )}
    </>
  );
}
