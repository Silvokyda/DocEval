import type { Metadata } from "next";
import { Ask } from "@/components/pages/ask";

export const metadata: Metadata = { title: "Question answering" };

export default function Page() {
  return <Ask />;
}
