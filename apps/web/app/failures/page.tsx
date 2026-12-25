import type { Metadata } from "next";
import { Suspense } from "react";
import { Failures } from "@/components/pages/failures";

export const metadata: Metadata = { title: "Failure explorer" };

export default function Page() {
  return (
    <Suspense>
      <Failures />
    </Suspense>
  );
}
