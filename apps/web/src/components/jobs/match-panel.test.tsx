import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { MatchPanel } from "@/components/jobs/match-panel";
import type { MatchResult } from "@/lib/auth-types";
import { scoreBand, scoreFormula, sourceHref } from "@/lib/matches";

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status });
}

const MATCH: MatchResult = {
  id: "m1",
  created_at: "2026-12-03T15:00:00Z",
  job_id: "j1",
  resume_id: "r1",
  resume_title: "CV 2026",
  overall_score: 63,
  base_score: 78.4,
  penalty: 15,
  eliminatory_cap: false,
  dimensions: [
    {
      key: "skills",
      label: "Competências",
      score: 75,
      weight: 0.5,
      base_weight: 0.35,
      justification: "3 de 4 requisito(s) atendido(s).",
      evidence: [],
    },
    {
      key: "sector",
      label: "Setor",
      score: null,
      weight: 0,
      base_weight: 0.05,
      justification: "Não foi possível comparar o setor.",
      evidence: [],
    },
  ],
  requirements: [
    {
      job_requirement_id: "q1",
      requirement: "Conhecimento em PostgreSQL",
      category: "tool",
      priority: "mandatory",
      is_eliminatory: false,
      status: "evidenced",
      rationale: "O CV menciona postgresql.",
      sources: [
        { id: "i1", label: "Desenvolvedora Back-end · Lumen Analytics" },
      ],
    },
    {
      job_requirement_id: "q2",
      requirement: "Formação em Computação",
      category: "education",
      priority: "mandatory",
      is_eliminatory: false,
      status: "missing",
      rationale: "Não encontramos isso no CV.",
      sources: [],
    },
  ],
  critical_gaps: [
    {
      job_requirement_id: "q2",
      requirement: "Formação em Computação",
      is_eliminatory: false,
    },
  ],
  strengths: [
    {
      summary: "Experiência com PostgreSQL",
      sources: [{ id: "i1", label: "Desenvolvedora Back-end" }],
    },
  ],
  improvement_opportunities: [],
  questions_for_user: [
    "Você tem formação em Computação que não está no currículo?",
  ],
  explanation: "O currículo mostra evidência para 1 de 2 requisitos.",
  limitations: ["Setor: não avaliável. Não foi possível comparar o setor."],
  scoring_version: "v1",
  prompt_version: "v1",
  ai_simulated: false,
  stale: false,
};

afterEach(() => vi.unstubAllGlobals());

describe("auxiliares da análise", () => {
  it("explica a conta e monta links para o CV", () => {
    expect(scoreFormula(MATCH)).toBe(
      "Média das dimensões: 78 − 15 (1 requisito obrigatório ausente) → 63",
    );
    expect(
      scoreFormula({
        ...MATCH,
        penalty: 0,
        critical_gaps: [],
        eliminatory_cap: true,
        overall_score: 40,
      }),
    ).toBe(
      "Média das dimensões: 78 limitada a 40 (requisito eliminatório ausente) → 40",
    );
    expect([scoreBand(85), scoreBand(50), scoreBand(20)]).toEqual([
      "high",
      "medium",
      "low",
    ]);
    expect(sourceHref("r1", "i1")).toBe("/curriculos/r1#item-i1");
  });
});

describe("MatchPanel", () => {
  it("sem análise, oferece analisar e mostra o resultado", async () => {
    const fetchMock = vi.fn((_url: string, init?: RequestInit) =>
      Promise.resolve(
        init?.method === "POST"
          ? json(201, MATCH)
          : json(404, { detail: "Vaga ainda não analisada." }),
      ),
    );
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    render(<MatchPanel jobId="j1" ready />);

    await user.click(
      await screen.findByRole("button", { name: "Analisar aderência" }),
    );
    expect(
      await screen.findByRole("img", { name: "Nota de aderência: 63 de 100" }),
    ).toBeInTheDocument();
    expect(screen.getByText(/É uma estimativa/)).toBeInTheDocument();
    expect(screen.getByText(/78 − 15/)).toBeInTheDocument();
  });

  it("mostra dimensões, lacunas, evidências com link e limitações", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() => Promise.resolve(json(200, MATCH))),
    );
    render(<MatchPanel jobId="j1" ready />);

    expect(
      await screen.findByRole("meter", { name: "Competências" }),
    ).toHaveAttribute("aria-valuenow", "75");
    expect(screen.getByRole("meter", { name: "Setor" })).toHaveAttribute(
      "aria-valuetext",
      "não avaliável",
    );
    expect(
      screen.getByRole("heading", { name: "Lacunas críticas" }),
    ).toBeInTheDocument();

    const evidenced = screen.getByRole("listitem", {
      name: "Conhecimento em PostgreSQL",
    });
    expect(within(evidenced).getByText("Atende")).toBeInTheDocument();
    expect(
      within(evidenced).getByRole("link", { name: /Lumen Analytics/ }),
    ).toHaveAttribute("href", "/curriculos/r1#item-i1");
    const missing = screen.getByRole("listitem", {
      name: "Formação em Computação",
    });
    expect(within(missing).getByText("Não atende")).toBeInTheDocument();
    expect(within(missing).queryByRole("link")).not.toBeInTheDocument();
    expect(
      screen.getByText(/formação em Computação que não está no currículo/),
    ).toBeInTheDocument();
    expect(screen.getByText(/Setor: não avaliável/)).toBeInTheDocument();
  });

  it("avisa quando a análise ficou desatualizada", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() => Promise.resolve(json(200, { ...MATCH, stale: true }))),
    );
    render(<MatchPanel jobId="j1" ready />);
    expect(
      await screen.findByText(/mudaram depois desta análise/),
    ).toBeInTheDocument();
  });

  it("explica o erro e leva para Currículos", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn((_url: string, init?: RequestInit) =>
        Promise.resolve(
          init?.method === "POST"
            ? json(400, {
                detail: "Confirme os itens do seu currículo antes da análise.",
              })
            : json(404, { detail: "x" }),
        ),
      ),
    );
    const user = userEvent.setup();
    render(<MatchPanel jobId="j1" ready />);
    await user.click(
      await screen.findByRole("button", { name: "Analisar aderência" }),
    );
    expect(await screen.findByText(/Confirme os itens/)).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "Ir para Currículos" }),
    ).toHaveAttribute("href", "/curriculos");
  });
});
