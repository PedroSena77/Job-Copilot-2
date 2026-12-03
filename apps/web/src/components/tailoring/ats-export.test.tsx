import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import {
  contactPayload,
  ContactForm,
} from "@/components/settings/contact-form";
import { AtsPanel, ExportPanel } from "@/components/tailoring/ats-export";
import type { AtsReport, TailoredResume } from "@/lib/auth-types";

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status });
}

const REPORT: AtsReport = {
  available: true,
  reason: null,
  coverage: 64,
  present: 3,
  total: 5,
  overused: ["Python"],
  format_checks: {},
  ats_check_version: "v1",
  terms: [
    {
      term: "Python",
      importance: "high",
      category: "technology",
      status: "present",
      mentions: 3,
      sources: [],
    },
    {
      term: "Node.js",
      importance: "high",
      category: "tool",
      status: "evidenced",
      mentions: 0,
      sources: [{ id: "i1", label: "Competências" }],
    },
    {
      term: "Kafka",
      importance: "low",
      category: "tool",
      status: "not_evidenced",
      mentions: 0,
      sources: [],
    },
  ],
};

const TR = {
  id: "t1",
  status: "approved",
  contact_ready: true,
  exports: [
    {
      id: "e1",
      created_at: "2026-12-03T17:00:00Z",
      format: "pdf",
      file_name: "Ana-Souza-Dev.pdf",
      format_checks: [
        {
          code: "selectable_text",
          label: "Texto selecionável",
          ok: true,
          detail: "",
        },
        {
          code: "dates",
          label: "Datas no formato MM/AAAA",
          ok: false,
          detail: "2019 - 2021",
        },
      ],
    },
  ],
} as unknown as TailoredResume;

afterEach(() => vi.unstubAllGlobals());

describe("AtsPanel", () => {
  it("mostra cobertura, grupos de termos, fonte do que pode entrar e excesso", () => {
    render(<AtsPanel report={REPORT} resumeId="r1" />);
    expect(
      screen.getByRole("meter", { name: "Cobertura de palavras-chave" }),
    ).toHaveAttribute("aria-valuenow", "64");
    expect(screen.getByText("3 de 5 termos")).toBeInTheDocument();
    const evidenced = screen.getByRole("list", {
      name: "Pode entrar (você comprova)",
    });
    expect(within(evidenced).getByText("Node.js")).toBeInTheDocument();
    expect(
      within(evidenced).getByRole("link", { name: "Competências" }),
    ).toHaveAttribute("href", "/curriculos/r1#item-i1");
    expect(
      within(
        screen.getByRole("list", { name: "Sem evidência (fica de fora)" }),
      ).getByText("Kafka"),
    ).toBeInTheDocument();
    expect(screen.getByText(/Repetido demais.*Python/)).toBeInTheDocument();
  });

  it("explica quando a vaga está incompleta", () => {
    render(
      <AtsPanel
        report={{
          ...REPORT,
          available: false,
          reason: "A descrição da vaga está incompleta.",
        }}
        resumeId="r1"
      />,
    );
    expect(
      screen.getByText("A descrição da vaga está incompleta."),
    ).toBeInTheDocument();
  });
});

describe("ExportPanel", () => {
  it("bloqueia antes da revisão e sem contato", () => {
    const props = { exports: [], exportPath: "/x", onExported: () => {} };
    const { rerender } = render(
      <ExportPanel ready={false} contactReady {...props} />,
    );
    expect(screen.getByText(/Fica liberado quando/)).toBeInTheDocument();
    rerender(<ExportPanel ready contactReady={false} {...props} />);
    expect(
      screen.getByRole("link", { name: /Dados de contato para o CV/ }),
    ).toHaveAttribute("href", "/configuracoes#contato");
  });

  it("gera o arquivo, baixa e mostra as checagens", async () => {
    const fetchMock = vi.fn((url: string, init?: RequestInit) =>
      Promise.resolve(
        init?.method === "POST"
          ? json(201, {
              ...TR.exports[0],
              id: "e2",
              file_name: "Ana-Souza-Dev.docx",
            })
          : new Response("arquivo", { status: 200 }),
      ),
    );
    vi.stubGlobal("fetch", fetchMock);
    const createObjectURL = vi.fn(() => "blob:x");
    vi.stubGlobal(
      "URL",
      Object.assign(URL, { createObjectURL, revokeObjectURL: vi.fn() }),
    );
    const onExported = vi.fn();
    const user = userEvent.setup();
    render(
      <ExportPanel
        ready
        contactReady
        exports={TR.exports}
        exportPath="/api/v1/tailored-resumes/t1/exports"
        onExported={onExported}
      />,
    );

    const checks = screen.getByRole("list", { name: "Checagens de formato" });
    expect(
      within(checks).getByText(/✓ Texto selecionável/),
    ).toBeInTheDocument();
    expect(
      within(checks).getByText(/✗ Datas no formato MM\/AAAA \(2019 - 2021\)/),
    ).toBeInTheDocument();

    await user.click(
      screen.getByRole("button", { name: "Baixar Word (.docx)" }),
    );
    await vi.waitFor(() => expect(onExported).toHaveBeenCalled());
    const post = fetchMock.mock.calls.find(
      ([, init]) => init?.method === "POST",
    );
    expect(JSON.parse(String(post?.[1]?.body))).toEqual({ format: "docx" });
    expect(fetchMock.mock.calls.at(-1)?.[0]).toMatch(
      /\/api\/v1\/exports\/e2\/download$/,
    );
    expect(createObjectURL).toHaveBeenCalled();
  });
});

describe("ContactForm", () => {
  it("converte campos vazios em nulo e salva", async () => {
    const form = new FormData();
    form.set("full_name", " Ana Souza ");
    form.set("phone", "");
    expect(contactPayload(form)).toMatchObject({
      full_name: "Ana Souza",
      phone: null,
      email: null,
    });

    const fetchMock = vi.fn((_url: string, init?: RequestInit) =>
      Promise.resolve(
        init?.method === "PUT"
          ? json(200, { full_name: "Ana Souza" })
          : json(200, null),
      ),
    );
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    render(<ContactForm />);
    await user.click(
      await screen.findByRole("button", { name: "Salvar contato" }),
    );
    expect(screen.getByText("Informe seu nome completo.")).toBeInTheDocument();
    await user.type(screen.getByLabelText("Nome completo"), "Ana Souza");
    await user.type(
      screen.getByLabelText("LinkedIn"),
      "https://www.linkedin.com/in/ana",
    );
    await user.click(screen.getByRole("button", { name: "Salvar contato" }));
    expect(
      await screen.findByText("Dados de contato salvos."),
    ).toBeInTheDocument();
    const put = fetchMock.mock.calls.find(([, init]) => init?.method === "PUT");
    expect(JSON.parse(String(put?.[1]?.body))).toMatchObject({
      full_name: "Ana Souza",
      linkedin_url: "https://www.linkedin.com/in/ana",
      city: null,
    });
  });
});
