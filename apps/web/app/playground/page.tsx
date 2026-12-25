import type { Metadata } from "next";
import { Playground } from "@/components/pages/playground";

export const metadata: Metadata = { title: "Retrieval playground" };

export default function Page() {
  return <Playground />;
}
