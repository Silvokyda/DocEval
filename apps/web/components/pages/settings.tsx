"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { PageHeader } from "@/components/app-shell";
import { ModelSelect, NumberInput, STRATEGIES } from "@/components/retrieval-fields";
import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { Badge, ErrorNote, Loading } from "@/components/ui/feedback";
import { Field, Input, Select } from "@/components/ui/fields";
import { adminKey, api, useAction, useSettings, type Defaults, type Settings, type Strategy } from "@/lib/api";
import { modelName, usd } from "@/lib/format";

function Access({ settings }: { settings: Settings }) {
  const client = useQueryClient();
  const [value, setValue] = useState("");
  const [rejected, setRejected] = useState(false);
  const [busy, setBusy] = useState(false);
  const save = async (key: string) => {
    setBusy(true);
    adminKey.set(key);
    const check = await api<Settings>("/settings").catch(() => null);
    const wrong = Boolean(key) && check !== null && !check.is_admin;
    if (wrong) adminKey.set("");
    setRejected(wrong);
    setValue("");
    await client.invalidateQueries();
    setBusy(false);
  };
  return (
    <Card>
      <CardHeader title="Access">
        <Badge tone={settings.is_admin ? "good" : "plain"}>{settings.is_admin ? "Admin access" : "Read-only"}</Badge>
      </CardHeader>
      <div className="space-y-3 p-4 text-sm">
        {!settings.admin_key_required ? (
          <p className="text-warn">
            The API has no admin key, so anyone who can reach it can change data. This is allowed only in development.
          </p>
        ) : settings.is_admin ? (
          <>
            <p className="text-muted">The key is kept in this browser tab and is forgotten when the tab closes.</p>
            <Button disabled={busy} onClick={() => save("")}>
              Forget the key
            </Button>
          </>
        ) : (
          <form
            className="flex flex-wrap items-end gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              void save(value.trim());
            }}
          >
            <Field label="Admin key" className="min-w-56 flex-1" hint="Needed to upload, edit, run experiments and use paid models.">
              <Input type="password" required autoComplete="off" value={value} onChange={(e) => setValue(e.target.value)} />
            </Field>
            <Button type="submit" variant="primary" size="md" className="mb-5" disabled={busy}>
              Use key
            </Button>
          </form>
        )}
        {rejected && <ErrorNote error={new Error("The API did not accept that key.")} />}
      </div>
    </Card>
  );
}

function DefaultsForm({ settings }: { settings: Settings }) {
  const { options, ceilings } = settings;
  const [value, setValue] = useState<Defaults>(settings.defaults);
  const set = (patch: Partial<Defaults>) => {
    save.reset();
    setValue({ ...value, ...patch });
  };
  const save = useAction((v: Defaults) => api("/settings", { method: "PUT", json: v }));
  const submit = (e: FormEvent) => {
    e.preventDefault();
    save.mutate(value);
  };
  return (
    <Card>
      <CardHeader title="Defaults" note="Used to fill in new questions and experiments. Existing results do not change." />
      <form onSubmit={submit} className="p-4">
        <fieldset disabled={!settings.is_admin} className="space-y-4">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
            <Field label="Strategy">
              <Select value={value.strategy} onChange={(e) => set({ strategy: e.target.value as Strategy })}>
                {Object.entries(STRATEGIES).map(([id, name]) => (
                  <option key={id} value={id}>
                    {name}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="Top K">
              <NumberInput value={value.top_k} onValue={(top_k) => set({ top_k })} min={1} max={50} />
            </Field>
            <Field label="Chunk size (characters)">
              <NumberInput value={value.chunk_size} onValue={(chunk_size) => set({ chunk_size })} min={200} max={4000} />
            </Field>
            <Field label="Chunk overlap">
              <NumberInput value={value.chunk_overlap} onValue={(chunk_overlap) => set({ chunk_overlap })} min={0} max={1000} />
            </Field>
            <Field label="Embedding model">
              <ModelSelect value={value.embedding_model} onValue={(embedding_model) => set({ embedding_model })} options={options.embedding_models} />
            </Field>
            <Field label="Reranker">
              <ModelSelect value={value.reranker_model} onValue={(reranker_model) => set({ reranker_model })} options={options.reranker_models} />
            </Field>
            <Field label="Answer model">
              <ModelSelect value={value.generation_model} onValue={(generation_model) => set({ generation_model })} options={options.generation_models} />
            </Field>
            <Field label="Prompt">
              <Select value={value.prompt_version} onChange={(e) => set({ prompt_version: e.target.value })}>
                {Object.keys(options.prompts).map((p) => (
                  <option key={p}>{p}</option>
                ))}
              </Select>
            </Field>
          </div>
          <div className="grid grid-cols-1 gap-3 border-t border-line pt-4 sm:grid-cols-3">
            <Field label="Experiment concurrency" hint={`At most ${ceilings.concurrency}`}>
              <NumberInput value={value.experiment_concurrency} onValue={(experiment_concurrency) => set({ experiment_concurrency })} min={1} max={ceilings.concurrency} />
            </Field>
            <Field label="Token limit per experiment" hint={`At most ${ceilings.max_tokens.toLocaleString("en")}`}>
              <NumberInput value={value.experiment_max_tokens} onValue={(experiment_max_tokens) => set({ experiment_max_tokens })} min={1} max={ceilings.max_tokens} />
            </Field>
            <Field label="Cost limit per experiment (USD)" hint={`At most $${ceilings.max_cost_usd.toFixed(2)}`}>
              <NumberInput value={value.experiment_max_cost_usd} onValue={(experiment_max_cost_usd) => set({ experiment_max_cost_usd })} min={0} max={ceilings.max_cost_usd} step="any" />
            </Field>
          </div>
          <div className="flex items-center gap-3">
            <Button type="submit" variant="primary" size="md" disabled={save.isPending}>
              {save.isPending ? "Saving…" : "Save defaults"}
            </Button>
            {save.isSuccess && <span role="status" className="text-sm text-good">Saved</span>}
            {!settings.is_admin && <span className="text-sm text-muted">Add the admin key to change these.</span>}
          </div>
          <ErrorNote error={save.error} />
        </fieldset>
      </form>
    </Card>
  );
}

export function SettingsPage() {
  const { data, error, refetch } = useSettings();
  return (
    <>
      <PageHeader title="Settings" />
      {!data ? (
        error ? <ErrorNote error={error} retry={refetch} /> : <Loading />
      ) : (
        <div className="space-y-4">
          <Access settings={data} />
          <DefaultsForm settings={data} />
          <div className="grid items-start gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader title="Providers" note="API keys are set as environment variables on the server and are never shown here." />
              <ul className="divide-y divide-line text-sm">
                {Object.entries(data.providers).map(([name, ready]) => (
                  <li key={name} className="flex items-center justify-between px-4 py-2">
                    <span className="capitalize">{name === "openai" ? "OpenAI" : name}</span>
                    <Badge tone={ready ? "good" : "plain"}>{ready ? "Configured" : "No key"}</Badge>
                  </li>
                ))}
              </ul>
              <p className="border-t border-line px-4 py-2.5 text-sm text-muted">
                Daily spending limit ${data.ceilings.daily_cost_usd.toFixed(2)}
                {data.spent_today_usd !== null && `, ${usd(data.spent_today_usd)} used today (estimated)`}
              </p>
            </Card>
            <Card>
              <CardHeader title="Price table" note="USD per million tokens, used for estimates. Unknown models are charged a high fallback." />
              <div className="overflow-x-auto">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Model</th>
                      <th className="num">Input</th>
                      <th className="num">Output</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(data.prices).map(([id, p]) => (
                      <tr key={id}>
                        <td title={id}>{modelName(id)}</td>
                        <td className="num">{p.input}</td>
                        <td className="num">{p.output}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          </div>
        </div>
      )}
    </>
  );
}
