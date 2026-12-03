import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { JobImport, JobList } from "@/components/jobs/job-library";
import { JobReview } from "@/components/jobs/job-review";
import type { JobDetail } from "@/lib/auth-types";
import { duplicateJobId, jobFacts, jobTitle } from "@/lib/jobs";

const push = vi.fn();
const replace = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push, replace }),
  usePathname: () => "/oportunidades",
  useParams: () => ({ id: "j1" }),
}));

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status });
}

const JOB: JobDetail = {
  id: "j1",
  created_at: "2026-12-03T00:00:00Z",
  updated_at: "2026-12-03T00:00:00Z",
  source: "manual_url",
  source_url: "https://lumen.example/vagas/1",
  external_id: null,
  company: "Lumen Analytics",
  title: "Desenvolvedor(a) Python Pleno",
  seniority: "mid",
  location: "São Paulo, SP",
  work_mode: "hybrid",
  salary: { raw: "R$ 9.000 a R$ 12.000" },
  description_completeness: "full",
  extraction_status: "ready",
  user_edited: false,
  posted_at: null,
  description_raw: "Texto original da vaga",
  requirements: [
    {
      id: "r1",
      created_at: "2026-12-03T00:00:00Z",
      requirement: "Experiência de 3 anos com Python",
      category: "experience",
      priority: "mandatory",
      is_eliminatory: false,
      evidence: "- Experiência de 3 anos com Python",
      user_edited: false,
    },
    {
      id: "r2",
      created_at: "2026-12-03T00:00:00Z",
      requirement: "AWS",
      category: "tool",
      priority: "preferred",
      is_eliminatory: false,
      evidence: "- AWS",
      user_edited: false,
    },
  ],
  ats_keywords: [
    {
      term: "Python",
      variants: [],
      category: "technology",
      importance: "high",
      occurrences: 4,
      evidence: "",
    },
    {
      term: "AWS",
      variants: [],
      category: "tool",
      importance: "medium",
      occurrences: 1,
      evidence: "",
    },
  ],
  responsibilities: ["Desenvolver APIs"],
  red_flags: [],
  sector: null,
  error: null,
  ai_simulated: true,
  ai_model: "fake-extractor-1",
};

const SETUP = (url: string) =>
  url.endsWith("/ai/status")
    ? json(200, { configured: true, provider: "fake", simulated: true })
    : url.endsWith("/consents")
      ? json(200, {
          policy_version: "v1",
          onboarding_complete: true,
          items: [{ purpose: "ai_processing", granted: true }],
        })
      : null;

const withoutMatch = (url: string) =>
  url.endsWith("/match")
    ? json(404, { detail: "Vaga ainda não analisada." })
    : null;

beforeEach(() => {
  push.mockReset();
  replace.mockReset();
});
afterEach(() => vi.unstubAllGlobals());

describe("auxiliares de vaga", () => {
  it("monta título, fatos e id de vaga repetida", () => {
    expect(jobTitle(JOB)).toBe(
      "Desenvolvedor(a) Python Pleno · Lumen Analytics",
    );
    expect(
      jobTitle({ ...JOB, title: null, extraction_status: "pending" }),
    ).toBe("Lendo a vaga…");
    expect(jobFacts(JOB)).toBe("Híbrido · São Paulo, SP · Pleno");
    expect(duplicateJobId({ message: "x", job_id: "j9" })).toBe("j9");
    expect(duplicateJobId("texto")).toBeNull();
  });
});

describe("JobImport", () => {
  it("importa por texto colado e abre a vaga", async () => {
    const fetchMock = vi.fn((url: string) =>
      Promise.resolve(
        SETUP(url) ??
          json(202, { ...JOB, id: "nova", extraction_status: "pending" }),
      ),
    );
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    render(<JobImport />);
    await screen.findByText(/IA simulada/);

    await user.type(screen.getByLabelText("Texto da vaga"), "curto");
    await user.click(
      screen.getByRole("button", { name: "Adicionar e ler com IA" }),
    );
    expect(screen.getByText(/descrição completa/)).toBeInTheDocument();

    await user.type(
      screen.getByLabelText("Texto da vaga"),
      " Desenvolvedor Python ".repeat(6),
    );
    await user.type(
      screen.getByLabelText("Link da vaga (opcional)"),
      "https://lumen.example/1",
    );
    await user.click(
      screen.getByRole("button", { name: "Adicionar e ler com IA" }),
    );
    await vi.waitFor(() =>
      expect(push).toHaveBeenCalledWith("/oportunidades/nova"),
    );
    const post = fetchMock.mock.calls.find(([url]) =>
      url.endsWith("/jobs/text"),
    );
    expect(post).toBeDefined();
  });

  it("explica site bloqueado e aponta vaga repetida", async () => {
    let calls = 0;
    vi.stubGlobal(
      "fetch",
      vi.fn((url: string) => {
        const setup = SETUP(url);
        if (setup) return Promise.resolve(setup);
        calls += 1;
        return Promise.resolve(
          calls === 1
            ? json(400, {
                detail:
                  "Não lemos páginas desse site. Use a opção Colar texto.",
              })
            : json(409, {
                detail: {
                  message: "Você já importou esta vaga.",
                  job_id: "j1",
                },
              }),
        );
      }),
    );
    const user = userEvent.setup();
    render(<JobImport />);
    await user.click(await screen.findByRole("tab", { name: "Colar link" }));
    const field = screen.getByLabelText("Link da vaga");
    await user.type(field, "https://www.linkedin.com/jobs/view/1");
    await user.click(
      screen.getByRole("button", { name: "Adicionar e ler com IA" }),
    );
    expect(
      await screen.findByText(/Não lemos páginas desse site/),
    ).toBeInTheDocument();

    await user.click(
      screen.getByRole("button", { name: "Adicionar e ler com IA" }),
    );
    expect(await screen.findByText(/já importou/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Abrir a vaga" })).toHaveAttribute(
      "href",
      "/oportunidades/j1",
    );
  });
});

describe("JobList", () => {
  it("lista as vagas importadas", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() => Promise.resolve(json(200, [JOB]))),
    );
    render(<JobList />);
    const link = await screen.findByRole("link", {
      name: /Desenvolvedor\(a\) Python Pleno · Lumen Analytics/,
    });
    expect(link).toHaveAttribute("href", "/oportunidades/j1");
    expect(within(link).getByText("Não analisada")).toBeInTheDocument();
  });
});

describe("JobReview", () => {
  it("mostra requisitos com trecho da vaga, palavras-chave e link original", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn((url: string) =>
        Promise.resolve(withoutMatch(url) ?? json(200, JOB)),
      ),
    );
    render(<JobReview id="j1" />);
    expect(
      await screen.findByRole("heading", {
        name: "Desenvolvedor(a) Python Pleno",
      }),
    ).toBeInTheDocument();
    expect(screen.getByText(/R\$ 9\.000 a R\$ 12\.000/)).toBeInTheDocument();
    const mandatory = screen.getByRole("listitem", {
      name: "Experiência de 3 anos com Python",
    });
    expect(within(mandatory).getByText(/Trecho da vaga/)).toBeInTheDocument();
    expect(
      within(screen.getByRole("list", { name: "Muito citados" })).getByText(
        "Python",
      ),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: /Abrir vaga original/ }),
    ).toHaveAttribute("href", "https://lumen.example/vagas/1");
    expect(screen.getByText(/lida por IA simulada/)).toBeInTheDocument();
  });

  it("edita um requisito", async () => {
    const fetchMock = vi.fn((url: string, init?: RequestInit) => {
      if (url.endsWith("/job-requirements/r2") && init?.method === "PATCH") {
        const body = JSON.parse(String(init.body)) as Record<string, unknown>;
        return Promise.resolve(
          json(200, { ...JOB.requirements[1], ...body, user_edited: true }),
        );
      }
      return Promise.resolve(withoutMatch(url) ?? json(200, JOB));
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    render(<JobReview id="j1" />);
    const card = await screen.findByRole("listitem", { name: "AWS" });
    await user.click(within(card).getByRole("button", { name: "Editar" }));
    await user.selectOptions(screen.getByLabelText("Peso"), "mandatory");
    await user.click(screen.getByRole("checkbox", { name: /Eliminatório/ }));
    await user.click(screen.getByRole("button", { name: "Salvar" }));

    const updated = await screen.findByRole("listitem", { name: "AWS" });
    expect(within(updated).getByText("Eliminatório")).toBeInTheDocument();
    expect(within(updated).getByText("Editado por você")).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: /Obrigatórios \(2\)/ }),
    ).toBeInTheDocument();
  });

  it("mostra a falha e permite tentar de novo", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() =>
        Promise.resolve(
          json(200, {
            ...JOB,
            extraction_status: "failed",
            error: "A IA não conseguiu ler.",
          }),
        ),
      ),
    );
    render(<JobReview id="j1" />);
    expect(
      await screen.findByText("A IA não conseguiu ler."),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Tentar ler de novo" }),
    ).toBeInTheDocument();
  });
});
