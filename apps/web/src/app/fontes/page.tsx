import type { Metadata } from "next";

import { ApiStatus } from "@/components/api-status";
import { SourcesPanel } from "@/components/discovery/sources";

export const metadata: Metadata = { title: "Fontes de vagas" };

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export default function SourcesPage() {
  return (
    <div className="flex max-w-4xl flex-col gap-6">
      <header>
        <h1 className="font-display text-3xl font-semibold">Fontes de vagas</h1>
        <p className="mt-2 text-sm text-muted-foreground">
          O que você procura e de onde o app traz as vagas.
        </p>
      </header>
      <SourcesPanel />
      <section aria-label="Status do servidor" className="text-sm">
        <ApiStatus apiUrl={API_URL} />
      </section>
    </div>
  );
}
