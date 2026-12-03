import type { Metadata } from "next";

import { JobImport, JobList } from "@/components/jobs/job-library";

export const metadata: Metadata = { title: "Oportunidades" };

export default function OpportunitiesPage() {
  return (
    <div className="flex max-w-4xl flex-col gap-6">
      <header>
        <h1 className="font-display text-3xl font-semibold">Oportunidades</h1>
        <p className="mt-2 text-sm text-muted-foreground">
          Vagas que você trouxe para analisar. Em breve, cada uma terá uma nota
          de aderência ao seu currículo.
        </p>
      </header>
      <JobImport />
      <JobList />
    </div>
  );
}
