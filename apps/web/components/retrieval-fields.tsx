"use client";

import { Field, Input, Select } from "@/components/ui/fields";
import type { RetrievalConfig, Settings, Strategy } from "@/lib/api";
import { modelName } from "@/lib/format";

export const STRATEGIES: Record<Strategy, string> = {
  keyword: "Keyword",
  semantic: "Semantic",
  hybrid: "Hybrid",
  hybrid_rerank: "Hybrid + rerank",
};

export function NumberInput({ value, onValue, ...props }: { value: number; onValue: (v: number) => void; min?: number; max?: number; step?: number | "any"; disabled?: boolean }) {
  return (
    <Input type="number" required value={Number.isNaN(value) ? "" : value} onChange={(e) => onValue(e.target.valueAsNumber)} {...props} />
  );
}

export function ModelSelect({ value, onValue, options, empty, ...props }: { value: string; onValue: (v: string) => void; options: string[]; empty?: string; disabled?: boolean }) {
  // A saved model that is no longer offered still shows, rather than silently changing.
  const all = value && !options.includes(value) ? [value, ...options] : options;
  return (
    <Select value={value} onChange={(e) => onValue(e.target.value)} {...props}>
      {empty !== undefined && <option value="">{empty}</option>}
      {all.map((id) => (
        <option key={id} value={id}>
          {id === "local:extractive" ? "Extractive baseline (offline, no LLM)" : modelName(id)}
        </option>
      ))}
    </Select>
  );
}

export function RetrievalFields({ value, onChange, options, hideStrategy }: { value: RetrievalConfig; onChange: (v: RetrievalConfig) => void; options: Settings["options"]; hideStrategy?: boolean }) {
  const set = (patch: Partial<RetrievalConfig>) => onChange({ ...value, ...patch });
  const hybrid = value.strategy.startsWith("hybrid");
  const rerank = value.strategy === "hybrid_rerank";
  return (
    <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
      {!hideStrategy && (
        <Field label="Strategy">
          <Select value={value.strategy} onChange={(e) => set({ strategy: e.target.value as Strategy })}>
            {Object.entries(STRATEGIES).map(([id, name]) => (
              <option key={id} value={id}>
                {name}
              </option>
            ))}
          </Select>
        </Field>
      )}
      <Field label="Top K">
        <NumberInput value={value.top_k} onValue={(top_k) => set({ top_k })} min={1} max={50} />
      </Field>
      <Field label="Minimum score">
        <NumberInput value={value.min_score} onValue={(min_score) => set({ min_score })} min={0} max={1} step="any" />
      </Field>
      <Field label="Chunk size (characters)">
        <NumberInput value={value.chunk_size} onValue={(chunk_size) => set({ chunk_size })} min={200} max={4000} />
      </Field>
      <Field label="Chunk overlap">
        <NumberInput value={value.chunk_overlap} onValue={(chunk_overlap) => set({ chunk_overlap })} min={0} max={1000} />
      </Field>
      {value.strategy !== "keyword" && (
        <Field label="Embedding model">
          <ModelSelect value={value.embedding_model} onValue={(embedding_model) => set({ embedding_model })} options={options.embedding_models} />
        </Field>
      )}
      {hybrid && (
        <>
          <Field label="Keyword weight">
            <NumberInput value={value.keyword_weight} onValue={(keyword_weight) => set({ keyword_weight })} min={0} max={10} step="any" />
          </Field>
          <Field label="Semantic weight">
            <NumberInput value={value.semantic_weight} onValue={(semantic_weight) => set({ semantic_weight })} min={0} max={10} step="any" />
          </Field>
        </>
      )}
      {rerank && (
        <>
          <Field label="Rerank candidates">
            <NumberInput value={value.rerank_candidates} onValue={(rerank_candidates) => set({ rerank_candidates })} min={1} max={100} />
          </Field>
          <Field label="Reranker">
            <ModelSelect value={value.reranker_model} onValue={(reranker_model) => set({ reranker_model })} options={options.reranker_models} />
          </Field>
        </>
      )}
    </div>
  );
}
