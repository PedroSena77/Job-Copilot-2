import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { Discoveries } from "@/components/discovery/discoveries";
import { searchPayload, SourcesPanel } from "@/components/discovery/sources";
import type { DiscoveredJob, DiscoveryStatus } from "@/lib/auth-types";

const push = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push, replace: vi.fn() }),
  usePathname: () => "/",
}));

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status });
}

const STATUS: DiscoveryStatus = {
  consent: true,
  searches: 1,
  follows: 0,
  companies_in_catalog: 4,
  open_jobs_in_catalog: 120,
  last_collected_at: null,
};

const ITEM: DiscoveredJob = {
  id: "d1",
  title: "Desenvolvedor Python Pleno",
  company: "Lumen Analytics",
  location: "Remote - Brazil",
  work_mode: "remote",
  source: "greenhouse",
  canonical_url: "https://job-boards.greenhouse.io/lumen/jobs/1",
  snippet: null,
  posted_at: "2026-12-01T10:00:00Z",
  prefilter_score: 95,
  prefilter_reasons: ["Palavra-chave no título: python", "Vaga remota"],
  low_confidence: false,
  status: "new",
  first_seen_at: "2026-12-03T10:00:00Z",
  job_id: null,
  search_name: "Python",
};

beforeEach(() => push.mockReset());
afterEach(() => vi.unstubAllGlobals());

describe("Discoveries", () => {
  it("mostra pré-relevância, motivos e link original; leva para Oportunidades", async () => {
    const fetchMock = vi.fn((url: string, init?: RequestInit) => {
      if (url.endsWith("/import"))
        return Promise.resolve(json(200, { job_id: "j9", created: true }));
      if (url.includes("/discovery/status"))
        return Promise.resolve(json(200, STATUS));
      return Promise.resolve(json(200, init?.method === "POST" ? {} : [ITEM]));
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    render(<Discoveries />);

    const card = await screen.findByRole("listitem", {
      name: "Desenvolvedor Python Pleno",
    });
    expect(within(card).getByText("95")).toBeInTheDocument();
    expect(within(card).getByText("pré-relevância")).toBeInTheDocument();
    expect(within(card).getByText("Vaga remota")).toBeInTheDocument();
    expect(
      within(card).getByText(/Greenhouse · busca “Python”/),
    ).toBeInTheDocument();
    expect(
      within(card).getByRole("link", { name: /Ver vaga original/ }),
    ).toHaveAttribute("href", "https://job-boards.greenhouse.io/lumen/jobs/1");
    await user.click(
      within(card).getByRole("button", { name: "Trazer para Oportunidades" }),
    );
    await vi.waitFor(() =>
      expect(push).toHaveBeenCalledWith("/oportunidades/j9"),
    );
  });

  it("orienta quando falta consentimento ou busca", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn((url: string) =>
        Promise.resolve(
          url.includes("/discovery/status")
            ? json(200, { ...STATUS, consent: false })
            : json(200, []),
        ),
      ),
    );
    const { unmount } = render(<Discoveries />);
    expect(await screen.findByText(/autorize a busca/)).toBeInTheDocument();
    unmount();

    vi.stubGlobal(
      "fetch",
      vi.fn((url: string) =>
        Promise.resolve(
          url.includes("/discovery/status")
            ? json(200, { ...STATUS, searches: 0 })
            : json(200, []),
        ),
      ),
    );
    render(<Discoveries />);
    expect(
      await screen.findByText(/Crie sua primeira busca/),
    ).toBeInTheDocument();
  });

  it("descarta e troca de aba", async () => {
    const fetchMock = vi.fn((url: string, init?: RequestInit) => {
      if (url.includes("/discovery/status"))
        return Promise.resolve(json(200, STATUS));
      if (init?.method === "POST")
        return Promise.resolve(json(200, { message: "ok" }));
      return Promise.resolve(
        json(200, url.includes("status=new") ? [ITEM] : []),
      );
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    render(<Discoveries />);
    const card = await screen.findByRole("listitem", {
      name: "Desenvolvedor Python Pleno",
    });
    await user.click(within(card).getByRole("button", { name: "Descartar" }));
    expect(
      await screen.findByText(/Nada novo por enquanto/),
    ).toBeInTheDocument();
    await user.click(screen.getByRole("tab", { name: "Descartadas" }));
    await vi.waitFor(() =>
      expect(
        fetchMock.mock.calls.some(([u]) =>
          String(u).includes("status=dismissed"),
        ),
      ).toBe(true),
    );
  });
});

describe("SourcesPanel", () => {
  it("monta a busca a partir do formulário", () => {
    const form = new FormData();
    form.set("name", " Python ");
    form.set("keywords", "python, back-end");
    form.append("work_modes", "remote");
    form.set("active", "on");
    expect(searchPayload(form)).toEqual({
      name: "Python",
      keywords: ["python", "back-end"],
      locations: [],
      work_modes: ["remote"],
      seniority: [],
      frequency: "daily",
      active: true,
    });
  });

  it("cria uma busca e mostra quantas vagas achou", async () => {
    const search = {
      id: "s1",
      created_at: "2026-12-03T10:00:00Z",
      updated_at: "2026-12-03T10:00:00Z",
      name: "Python",
      keywords: ["python"],
      locations: [],
      work_modes: [],
      seniority: [],
      sources: [],
      frequency: "daily",
      active: true,
      last_run_at: null,
    };
    let created = false;
    vi.stubGlobal(
      "fetch",
      vi.fn((url: string, init?: RequestInit) => {
        if (init?.method === "POST" && url.endsWith("/saved-searches")) {
          created = true;
          return Promise.resolve(json(201, { search, new_discoveries: 3 }));
        }
        if (url.includes("/discovery/status"))
          return Promise.resolve(json(200, { ...STATUS, searches: 0 }));
        if (url.endsWith("/saved-searches"))
          return Promise.resolve(json(200, created ? [search] : []));
        return Promise.resolve(json(200, []));
      }),
    );
    const user = userEvent.setup();
    render(<SourcesPanel />);
    await user.click(await screen.findByRole("button", { name: "Nova busca" }));
    await user.click(screen.getByRole("button", { name: "Salvar e buscar" }));
    expect(
      screen.getByText(/pelo menos uma palavra-chave/),
    ).toBeInTheDocument();
    await user.type(screen.getByLabelText("Nome da busca"), "Python");
    await user.type(screen.getByLabelText("Palavras-chave"), "python");
    await user.click(screen.getByRole("button", { name: "Salvar e buscar" }));
    expect(
      await screen.findByText(/3 vaga\(s\) nova\(s\) em Descobertas/),
    ).toBeInTheDocument();
    expect(
      await screen.findByRole("listitem", { name: "Python" }),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/A coleta começa quando o app estiver no ar/),
    ).toBeInTheDocument();
  });

  it("explica quando a empresa não usa Greenhouse ou Lever", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn((url: string, init?: RequestInit) => {
        if (init?.method === "POST")
          return Promise.resolve(
            json(400, {
              detail:
                "Por enquanto só dá para seguir empresas que usam Greenhouse ou Lever.",
            }),
          );
        if (url.includes("/discovery/status"))
          return Promise.resolve(json(200, STATUS));
        return Promise.resolve(json(200, []));
      }),
    );
    const user = userEvent.setup();
    render(<SourcesPanel />);
    await user.type(
      await screen.findByLabelText("Link da página de vagas"),
      "https://www.linkedin.com/company/x",
    );
    await user.click(screen.getByRole("button", { name: "Seguir" }));
    expect(await screen.findByText(/Greenhouse ou Lever/)).toBeInTheDocument();
  });
});
