export const pct = (value: number | null | undefined, digits = 1) =>
  value == null ? "n/a" : `${(value * 100).toFixed(digits)}%`;

export const ms = (value: number | null | undefined) =>
  value == null ? "n/a" : value < 10_000 ? `${Math.round(value).toLocaleString("en")} ms` : `${(value / 1000).toFixed(1)} s`;

export const usd = (value: number | null | undefined) =>
  value == null ? "n/a" : value === 0 ? "$0" : `$${value.toFixed(value < 0.01 ? 5 : 4)}`;

export const when = (iso: string | null | undefined) =>
  iso ? new Date(iso).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" }) : "n/a";

export const bytes = (n: number) => (n < 1024 * 1024 ? `${Math.ceil(n / 1024)} KB` : `${(n / 1024 / 1024).toFixed(1)} MB`);

/** "retrieval_miss" -> "Retrieval miss" */
export const label = (value: string) => {
  const text = value.replaceAll("_", " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
};

/** "openai:gpt-4o-mini" -> "gpt-4o-mini" */
export const modelName = (id: string) => (id === "none" ? "Retrieval only" : id.split(/[:/]/).pop()!);
