import type { Metadata } from "next";
import { Suspense } from "react";
import { Datasets } from "@/components/pages/datasets";

export const metadata: Metadata = { title: "Evaluation datasets" };

export default function Page() {
  return (
    <Suspense>
      <Datasets />
    </Suspense>
  );
}
