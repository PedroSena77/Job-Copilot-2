import type { Metadata } from "next";

import { ResumeLibrary } from "@/components/resumes/resume-library";

export const metadata: Metadata = { title: "Currículos" };

export default function ResumesPage() {
  return (
    <div className="flex max-w-4xl flex-col gap-6">
      <header>
        <h1 className="font-display text-3xl font-semibold">Currículos</h1>
        <p className="mt-2 text-sm text-muted-foreground">
          Seu currículo base é a fonte de tudo o que o app gera. Revise cada
          item com cuidado.
        </p>
      </header>
      <ResumeLibrary />
    </div>
  );
}
