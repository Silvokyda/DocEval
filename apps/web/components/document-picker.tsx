"use client";

import { ErrorNote } from "@/components/ui/feedback";
import { Check } from "@/components/ui/fields";
import { useApi, type Doc } from "@/lib/api";

/** An empty selection means all documents. */
export function DocumentPicker({ value, onChange }: { value: string[]; onChange: (ids: string[]) => void }) {
  const { data, error } = useApi<Doc[]>("/documents");
  const ready = data?.filter((d) => d.status === "ready") ?? [];
  return (
    <fieldset>
      <legend className="mb-1 text-xs font-medium text-muted">Search in {value.length ? `${value.length} selected` : "all documents"}</legend>
      <ErrorNote error={error} />
      <div className="grid gap-1.5 sm:grid-cols-2">
        {ready.map((d) => (
          <Check
            key={d.id}
            label={d.title}
            checked={value.includes(d.id)}
            onChange={(e) => onChange(e.target.checked ? [...value, d.id] : value.filter((id) => id !== d.id))}
          />
        ))}
      </div>
    </fieldset>
  );
}
