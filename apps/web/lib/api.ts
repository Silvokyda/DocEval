import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

export const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/$/, "");

const KEY = "doceval-admin-key";
/** Kept for this tab only. The server checks it on every request; the UI only hides what would fail. */
export const adminKey = {
  get: () => (typeof window === "undefined" ? "" : (sessionStorage.getItem(KEY) ?? "")),
  set: (value: string) => (value ? sessionStorage.setItem(KEY, value) : sessionStorage.removeItem(KEY)),
};

export async function api<T>(path: string, init: { method?: string; json?: unknown; form?: FormData } = {}): Promise<T> {
  const headers: Record<string, string> = {};
  const key = adminKey.get();
  if (key) headers.Authorization = `Bearer ${key}`;
  if (init.json !== undefined) headers["Content-Type"] = "application/json";
  let response: Response;
  try {
    response = await fetch(`${API_URL}/api${path}`, {
      method: init.method ?? "GET",
      headers,
      body: init.form ?? (init.json !== undefined ? JSON.stringify(init.json) : undefined),
    });
  } catch {
    throw new Error("Cannot reach the DocEval API. Check that it is running.");
  }
  if (response.status === 204) return undefined as T;
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = body?.detail;
    // FastAPI validation errors arrive as a list of {loc, msg}.
    const message = Array.isArray(detail)
      ? detail.map((d) => `${d.loc?.slice(1).join(".")}: ${d.msg.replace("Value error, ", "")}`.replace(/^: /, "")).join("; ")
      : detail;
    throw new Error(message || `The request failed (HTTP ${response.status}).`);
  }
  return body as T;
}

export type Doc = {
  id: string;
  filename: string;
  title: string;
  source_url: string | null;
  checksum: string;
  size_bytes: number;
  status: "pending" | "processing" | "ready" | "needs_ocr" | "failed";
  error: string | null;
  page_count: number;
  ocr_pages: number[];
  chunk_count: number;
  version: number;
  created_at: string;
};

export type Strategy = "keyword" | "semantic" | "hybrid" | "hybrid_rerank";
export type RetrievalConfig = {
  strategy: Strategy;
  top_k: number;
  chunk_size: number;
  chunk_overlap: number;
  embedding_model: string;
  keyword_weight: number;
  semantic_weight: number;
  reranker_model: string;
  rerank_candidates: number;
  min_score: number;
};
export type Hit = {
  rank: number;
  chunk_id: string;
  document_id: string;
  document: string;
  title: string;
  page_number: number;
  text: string;
  score: number;
  components: Record<string, number>;
};
export type Retrieval = { strategy: Strategy; hits: Hit[]; timings_ms: Record<string, number> };
export type Citation = {
  source: string;
  chunk_id: string;
  document_id: string;
  document: string;
  page_number: number;
  quote: string;
  quote_verified: boolean;
  evidence: string;
};
export type Answer = {
  answer: string;
  sufficient_evidence: boolean;
  abstention_reason: string | null;
  citations: Citation[];
  invalid_citations: string[];
  raw_answer: string;
  model: string;
  prompt_version: string;
  prompt_hash: string;
  input_tokens: number;
  output_tokens: number;
  generation_ms: number;
  cost_usd: number;
  cached: boolean;
};
export type AskResult = Answer & { retrieval_ms: number; retrieval: Retrieval };

export type Source = { document: string; pages: number[]; evidence: string; relevance: number; any_of: string };
export type CaseInput = {
  key: string;
  question: string;
  expected_answer: string;
  answer_type: "text" | "numeric";
  must_include: string[];
  expected_sources: Source[];
  answerable: boolean;
  difficulty: "easy" | "medium" | "hard";
  category: string;
  notes: string;
};
export type ReviewStatus = "unreviewed" | "source_checked" | "human_reviewed";
export type EvalCase = CaseInput & { id: string; review_status: ReviewStatus; reviewer: string | null; reviewed_at: string | null };
export type Dataset = {
  id: string;
  name: string;
  description: string;
  version: number;
  read_only: boolean;
  case_count: number;
  review_counts: Partial<Record<ReviewStatus, number>>;
  updated_at: string;
};
export type DatasetDetail = Dataset & { cases: EvalCase[] };

export type Mean = { mean: number | null; n: number };
export type Latency = { n: number; mean: number | null; p50: number | null; p95: number | null };
export type Metrics = {
  count: number;
  error_count: number;
  error_rate: number | null;
  deterministic: Record<string, Mean>;
  judged: Record<string, Mean>;
  latency_ms: { retrieval: Latency; generation: Latency; end_to_end: Latency; cached_generations: number };
  input_tokens: number;
  output_tokens: number;
  estimated_cost_usd: number;
  spent_usd: number;
  failures: Record<string, number>;
  by_category: Record<string, Mean>;
};
export type RunConfig = {
  retrieval: RetrievalConfig;
  generation_model: string;
  prompt_version: string;
  judge_model: string | null;
  use_cache: boolean;
};
export type ExperimentConfig = { id: string; label: string; config: RunConfig; metrics: Metrics | Record<string, never> };
export type Experiment = {
  id: string;
  name: string;
  dataset_id: string | null;
  dataset_name: string;
  dataset_version: number;
  case_count: number;
  status: string;
  error: string | null;
  completed_count: number;
  total_count: number;
  limits: { concurrency: number; max_tokens: number; max_cost_usd: number };
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  configs: ExperimentConfig[];
};
export type Paired = {
  n: number;
  difference: number;
  ci_low: number;
  ci_high: number;
  better: number;
  worse: number;
  conclusive: boolean;
};
export type ExperimentDetail = Experiment & {
  documents: { id: string; filename: string; title: string; version: number; checksum: string }[];
  comparisons: { baseline: string; config: string; config_id: string; recall_at_k: Paired | null; answer_correct: Paired | null }[];
};
export type ResultRow = {
  id: string;
  config_id: string;
  config_label: string;
  case_key: string;
  question: string;
  category: string;
  answer_correct: number | null;
  recall_at_k: number | null;
  citation_precision: number | null;
  failure: string | null;
  overridden: boolean;
  reviewed: boolean;
};
export type ResultDetail = {
  id: string;
  experiment_id: string;
  config_label: string;
  case: CaseInput & { review_status: ReviewStatus };
  error: string | null;
  attempts: number;
  retrieval: Retrieval | Record<string, never>;
  answer: Answer | Record<string, never>;
  scores: Record<string, unknown>;
  failure: string | null;
  failure_override: string | null;
  review_notes: string;
  reviewed_by: string | null;
  reviewed_at: string | null;
  documents: Record<string, string>;
};

export type Defaults = {
  chunk_size: number;
  chunk_overlap: number;
  embedding_model: string;
  reranker_model: string;
  generation_model: string;
  prompt_version: string;
  strategy: Strategy;
  top_k: number;
  experiment_concurrency: number;
  experiment_max_tokens: number;
  experiment_max_cost_usd: number;
};
export type Settings = {
  defaults: Defaults;
  options: { generation_models: string[]; embedding_models: string[]; reranker_models: string[]; prompts: Record<string, string> };
  providers: Record<string, boolean>;
  prices: Record<string, { input: number; output: number }>;
  is_admin: boolean;
  admin_key_required: boolean;
  ceilings: { concurrency: number; max_tokens: number; max_cost_usd: number; daily_cost_usd: number; upload_mb: number };
  spent_today_usd: number | null;
};
export type Overview = {
  counts: { documents: number; documents_needing_attention: number; datasets: number; experiments: number };
  experiments: Experiment[];
  failures: Record<string, number>;
};

export const FAILURES = [
  "retrieval_miss",
  "incorrect_ranking",
  "insufficient_context",
  "incorrect_answer",
  "invalid_citation",
  "unsupported_claim",
  "incorrect_abstention",
  "provider_error",
];
export const CATEGORIES = [
  "factual",
  "numerical",
  "multi_page",
  "multi_document",
  "unanswerable",
  "ambiguous",
  "citation_sensitive",
  "prompt_injection",
];

export const isActive = (status: string) => ["pending", "processing", "queued", "running"].includes(status);
export const hasMetrics = (m: ExperimentConfig["metrics"]): m is Metrics => "deterministic" in m;

export function useApi<T>(path: string | null, refetch?: (data: T | undefined) => number | false) {
  return useQuery<T, Error>({
    queryKey: [path],
    queryFn: () => api<T>(path!),
    enabled: path !== null,
    refetchInterval: refetch ? (query) => refetch(query.state.data as T | undefined) : false,
  });
}

/** Runs a change, then refreshes everything on screen so no view keeps stale data. */
export function useAction<V, R = unknown>(run: (value: V) => Promise<R>, onDone?: (result: R, value: V) => void) {
  const client = useQueryClient();
  return useMutation<R, Error, V>({
    mutationFn: run,
    onSuccess: async (result, value) => {
      await client.invalidateQueries();
      onDone?.(result, value);
    },
  });
}

export const useSettings = () => useApi<Settings>("/settings");

export const defaultRetrieval = (d: Defaults): RetrievalConfig => ({
  strategy: d.strategy,
  top_k: d.top_k,
  chunk_size: d.chunk_size,
  chunk_overlap: d.chunk_overlap,
  embedding_model: d.embedding_model,
  keyword_weight: 1,
  semantic_weight: 1,
  reranker_model: d.reranker_model,
  rerank_candidates: 20,
  min_score: 0,
});
