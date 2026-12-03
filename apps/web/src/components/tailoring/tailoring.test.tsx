import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { TailoredReview } from "@/components/tailoring/tailored-review";
import type { TailoredChange, TailoredResume } from "@/lib/auth-types";
import { allChanges, progressText, shownText } from "@/lib/tailoring";

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status });
}

const SRC = [{ id: "i1", label: "Desenvolvedora Back-end · Lumen Analytics" }];

function change(
  id: string,
  text: string,
  extra: Partial<TailoredChange> = {},
): TailoredChange {
  return {
    id,
    section: "experience",
    change_type: "keep",
    original_text: null,
    generated_text: text,
    final_text: null,
    confidence: "high",
    flags: [],
    review_status: "pending",
    sources: SRC,
    ...extra,
  };
}

const TR: TailoredResume = {
  id: "t1",
  created_at: "2026-12-03T16:00:00Z",
  job_id: "j1",
  resume_id: "r1",
  resume_title: "CV 2026",
  status: "draft",
  headline: change("h", "Desenvolvedora Back-end | Python", {
    section: "headline",
    change_type: "rewrite",
  }),
  summary: [],
  experiences: [
    {
      resume_item_id: "i1",
      title: "Desenvolvedora Back-end",
      subtitle: "Lumen Analytics · 03/2021 - atual",
      changes: [
        change(
          "c1",
          "Desenvolveu a API de conciliação em FastAPI e PostgreSQL.",
        ),
        change("c2", "Reduziu em 45% o tempo de processamento.", {
          change_type: "rewrite",
          original_text: "Reduziu em 30% o tempo de processamento de lotes.",
          confidence: "low",
          flags: [
            { code: "new_number", label: "Número que não aparece nas fontes" },
          ],
        }),
      ],
    },
  ],
  skills: [change("s1", "Python", { section: "skills" })],
  projects: [],
  omitted: [],
  questions: [
    {
      id: "q1",
      question: "Você já usou Kafka?",
      related_requirement: "Kafka",
      status: "open",
      item_id: null,
    },
  ],
  keywords_used: [],
  changes_summary: ["Experiências reordenadas."],
  rejected: [
    {
      section: "experience",
      text: "Criou dashboards em Power BI.",
      reason: "sem fonte válida",
    },
  ],
  counts: {
    pending: 4,
    approved: 0,
    edited: 0,
    rejected: 0,
    flagged_pending: 1,
    open_questions: 1,
  },
  ats: null,
  exports: [],
  contact_ready: false,
  ai_simulated: false,
  prompt_version: "v2",
  stale: false,
};

const JOB = {
  id: "j1",
  title: "Desenvolvedor(a) Python Pleno",
  company: "Lumen Analytics",
};

afterEach(() => vi.unstubAllGlobals());

describe("auxiliares do CV direcionado", () => {
  it("lista frases, mostra texto final e resume o andamento", () => {
    expect(allChanges(TR).map((c) => c.id)).toEqual(["h", "c1", "c2", "s1"]);
    expect(shownText({ ...TR.skills[0]!, final_text: "Python 3" })).toBe(
      "Python 3",
    );
    expect(progressText(TR)).toBe(
      "4 frase(s) a revisar · 1 com alerta · 1 pergunta(s) abertas",
    );
    expect(
      progressText({
        ...TR,
        counts: { ...TR.counts, pending: 0, open_questions: 0 },
      }),
    ).toBe("Tudo revisado.");
  });
});

describe("TailoredReview", () => {
  it("sem versão, oferece gerar", async () => {
    const fetchMock = vi.fn((url: string, init?: RequestInit) => {
      if (url.endsWith("/tailored-resume") && init?.method === "POST")
        return Promise.resolve(json(201, TR));
      if (url.endsWith("/tailored-resume"))
        return Promise.resolve(json(404, { detail: "x" }));
      return Promise.resolve(json(200, JOB));
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    render(<TailoredReview jobId="j1" />);
    await user.click(
      await screen.findByRole("button", { name: "Gerar CV direcionado" }),
    );
    expect(
      await screen.findByRole("heading", { name: "Experiências" }),
    ).toBeInTheDocument();
  });

  it("mostra fatos copiados, alertas, fontes, perguntas e frases barradas", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn((url: string) =>
        Promise.resolve(json(200, url.endsWith("/tailored-resume") ? TR : JOB)),
      ),
    );
    render(<TailoredReview jobId="j1" />);

    expect(
      await screen.findByText("Lumen Analytics · 03/2021 - atual"),
    ).toBeInTheDocument();
    const flagged = screen.getByRole("listitem", {
      name: "Reduziu em 45% o tempo de processamento.",
    });
    expect(
      within(flagged).getByText(/Número que não aparece nas fontes/),
    ).toBeInTheDocument();
    expect(within(flagged).getByText(/Antes:/)).toBeInTheDocument();
    expect(
      within(flagged).getByRole("link", { name: /Lumen Analytics/ }),
    ).toHaveAttribute("href", "/curriculos/r1#item-i1");
    expect(
      screen.getByRole("form", { name: "Você já usou Kafka?" }),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Criou dashboards em Power BI."),
    ).toBeInTheDocument();
    expect(
      screen.getByText(
        "4 frase(s) a revisar · 1 com alerta · 1 pergunta(s) abertas",
      ),
    ).toBeInTheDocument();
  });

  it("aprova, edita e responde pergunta", async () => {
    const calls: { url: string; body: unknown }[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn((url: string, init?: RequestInit) => {
        if (init?.method === "PATCH" || init?.method === "POST") {
          const body = JSON.parse(String(init.body ?? "{}")) as Record<
            string,
            unknown
          >;
          calls.push({ url, body });
          if (url.includes("/questions/")) {
            return Promise.resolve(
              json(200, {
                ...TR,
                questions: [
                  { ...TR.questions[0], status: "answered", item_id: "novo" },
                ],
              }),
            );
          }
          const status = body.action === "edit" ? "edited" : "approved";
          const updated = {
            ...TR,
            experiences: [
              {
                ...TR.experiences[0],
                changes: TR.experiences[0]!.changes.map((c) =>
                  url.endsWith(c.id)
                    ? {
                        ...c,
                        review_status: status,
                        final_text:
                          (body.final_text as string) ?? c.generated_text,
                      }
                    : c,
                ),
              },
            ],
          };
          return Promise.resolve(json(200, updated));
        }
        return Promise.resolve(
          json(200, url.endsWith("/tailored-resume") ? TR : JOB),
        );
      }),
    );
    const user = userEvent.setup();
    render(<TailoredReview jobId="j1" />);

    const first = await screen.findByRole("listitem", {
      name: /Desenvolveu a API de conciliação/,
    });
    await user.click(within(first).getByRole("button", { name: "Aprovar" }));
    expect(await screen.findByText("Aprovada")).toBeInTheDocument();

    const flagged = screen.getByRole("listitem", {
      name: "Reduziu em 45% o tempo de processamento.",
    });
    await user.click(within(flagged).getByRole("button", { name: "Editar" }));
    const box = screen.getByLabelText("Seu texto");
    await user.clear(box);
    await user.type(box, "Reduziu em 30% o tempo de processamento de lotes.");
    await user.click(screen.getByRole("button", { name: "Salvar texto" }));
    expect(await screen.findByText("Editada por você")).toBeInTheDocument();
    expect(calls[1]).toEqual({
      url: expect.stringMatching(/\/api\/v1\/tailored-changes\/c2$/),
      body: {
        action: "edit",
        final_text: "Reduziu em 30% o tempo de processamento de lotes.",
      },
    });

    const question = screen.getByRole("form", { name: "Você já usou Kafka?" });
    await user.click(
      within(question).getByRole("button", { name: "Salvar no meu currículo" }),
    );
    expect(
      within(question).getByText(/Escreva a resposta/),
    ).toBeInTheDocument();
    await user.type(within(question).getByLabelText(/Sua resposta/), "Kafka");
    await user.click(
      within(question).getByRole("button", { name: "Salvar no meu currículo" }),
    );
    expect(
      await screen.findByText(/respondida e salva no seu currículo/),
    ).toBeInTheDocument();
    expect(calls[2]!.body).toEqual({ answer: "Kafka", kind: "skill" });
  });
});
