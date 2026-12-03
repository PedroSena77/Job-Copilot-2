import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { itemPayload } from "@/components/resumes/item-card";
import { ResumeLibrary } from "@/components/resumes/resume-library";
import { ResumeReview } from "@/components/resumes/resume-review";
import type { ResumeItem } from "@/lib/auth-types";
import {
  formatPeriod,
  fromMonth,
  linesToBullets,
  toMonth,
} from "@/lib/resumes";

const push = vi.fn();
const replace = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push, replace }),
  usePathname: () => "/curriculos",
  useParams: () => ({ id: "r1" }),
}));

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status });
}

const ITEM: ResumeItem = {
  id: "i1",
  created_at: "2026-12-03T00:00:00Z",
  updated_at: "2026-12-03T00:00:00Z",
  resume_id: "r1",
  type: "experience",
  origin: "extracted",
  order_index: 0,
  company: "Lumen Analytics",
  role: "Desenvolvedora Back-end",
  institution: null,
  start_date: "2021-03-01",
  end_date: null,
  is_current: true,
  location: null,
  description: null,
  bullets: [{ id: "b1", text: "Desenvolveu a API de conciliação." }],
  skills: ["Python"],
  measurable_results: [],
  user_verified: false,
};

const DETAIL = {
  id: "r1",
  created_at: "2026-12-03T00:00:00Z",
  updated_at: "2026-12-03T00:00:00Z",
  title: "CV 2026",
  mime_type: "application/pdf",
  status: "needs_review",
  is_base: true,
  items: [ITEM],
  review_notes: ["Experiência sem data de início: Estagiária"],
  error: null,
  ai_simulated: true,
  ai_model: "fake-extractor-1",
};

beforeEach(() => {
  push.mockReset();
  replace.mockReset();
});
afterEach(() => vi.unstubAllGlobals());

describe("auxiliares de currículo", () => {
  it("converte datas e tópicos", () => {
    expect(toMonth("2021-03-01")).toBe("2021-03");
    expect(fromMonth("2021-03")).toBe("2021-03-01");
    expect(fromMonth("")).toBeNull();
    expect(formatPeriod(ITEM)).toMatch(/2021.*atual/);
    const bullets = linesToBullets("Primeiro\n\n  Segundo  ", [
      { id: "b1", text: "antigo" },
    ]);
    expect(bullets[0]).toEqual({ id: "b1", text: "Primeiro" });
    expect(bullets[1]?.text).toBe("Segundo");
  });

  it("monta só os campos do tipo de item", () => {
    const form = new FormData();
    form.set("role", "Dev");
    form.set("company", "ACME");
    form.set("start", "2020-01");
    form.set("end", "2022-06");
    form.set("bullets", "Fez A\nFez B");
    form.set("skills", "Python, SQL");
    const exp = itemPayload("experience", form, null);
    expect(exp).toMatchObject({
      role: "Dev",
      company: "ACME",
      start_date: "2020-01-01",
      end_date: "2022-06-01",
      is_current: false,
      skills: ["Python", "SQL"],
    });
    expect((exp.bullets as unknown[]).length).toBe(2);
    const skill = itemPayload("skill", form, null);
    expect(Object.keys(skill)).toEqual(["skills"]);
  });
});

describe("ResumeLibrary", () => {
  it("avisa quando a IA é simulada e envia o arquivo", async () => {
    const fetchMock = vi.fn((url: string, init?: RequestInit) => {
      if (url.endsWith("/api/v1/resumes") && init?.method === "POST") {
        return Promise.resolve(json(202, { ...DETAIL, id: "novo" }));
      }
      if (url.endsWith("/api/v1/resumes"))
        return Promise.resolve(json(200, []));
      if (url.endsWith("/ai/status"))
        return Promise.resolve(
          json(200, { configured: true, provider: "fake", simulated: true }),
        );
      return Promise.resolve(
        json(200, {
          policy_version: "v1",
          onboarding_complete: true,
          items: [{ purpose: "ai_processing", granted: true }],
        }),
      );
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    render(<ResumeLibrary />);

    expect(await screen.findByText(/IA simulada/)).toBeInTheDocument();
    const file = new File(["%PDF-1.4"], "cv.pdf", { type: "application/pdf" });
    await user.upload(screen.getByLabelText("Arquivo"), file);
    await user.click(
      screen.getByRole("button", { name: "Enviar e ler com IA" }),
    );

    await vi.waitFor(() =>
      expect(push).toHaveBeenCalledWith("/curriculos/novo"),
    );
    const post = fetchMock.mock.calls.find(
      ([, init]) => init?.method === "POST",
    );
    expect(post?.[1]?.body).toBeInstanceOf(FormData);
    expect(post?.[1]?.headers).not.toHaveProperty("Content-Type");
  });

  it("pede a autorização de IA antes do envio", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn((url: string) =>
        Promise.resolve(
          url.endsWith("/consents")
            ? json(200, {
                policy_version: "v1",
                onboarding_complete: true,
                items: [{ purpose: "ai_processing", granted: false }],
              })
            : url.endsWith("/ai/status")
              ? json(200, {
                  configured: true,
                  provider: "anthropic",
                  simulated: false,
                })
              : json(200, []),
        ),
      ),
    );
    render(<ResumeLibrary />);
    expect(await screen.findByText(/autorize/)).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Enviar e ler com IA" }),
    ).not.toBeInTheDocument();
  });
});

describe("ResumeReview", () => {
  it("mostra os itens a revisar e confirma um item", async () => {
    const fetchMock = vi.fn((url: string, init?: RequestInit) => {
      if (url.endsWith("/resume-items/i1") && init?.method === "PATCH") {
        return Promise.resolve(json(200, { ...ITEM, user_verified: true }));
      }
      return Promise.resolve(json(200, DETAIL));
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    render(<ResumeReview id="r1" />);

    const card = await screen.findByRole("article", {
      name: /Desenvolvedora Back-end · Lumen Analytics/,
    });
    expect(
      screen.getByText("Experiência sem data de início: Estagiária"),
    ).toBeInTheDocument();
    expect(screen.getByText(/lido pela IA simulada/)).toBeInTheDocument();
    expect(screen.getByText("1 item(ns) ainda a revisar.")).toBeInTheDocument();

    await user.click(
      within(card).getByRole("button", { name: "Está correto" }),
    );
    expect(await within(card).findByText("Confirmado")).toBeInTheDocument();
    expect(screen.getByText("Tudo confirmado.")).toBeInTheDocument();
    const patch = fetchMock.mock.calls.find(
      ([, init]) => init?.method === "PATCH",
    );
    expect(JSON.parse(String(patch?.[1]?.body))).toEqual({
      user_verified: true,
    });
  });

  it("explica a falha e oferece tentar de novo", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() =>
        Promise.resolve(
          json(200, {
            ...DETAIL,
            status: "failed",
            items: [],
            error: "Não encontramos texto no arquivo.",
          }),
        ),
      ),
    );
    render(<ResumeReview id="r1" />);
    expect(
      await screen.findByText("Não encontramos texto no arquivo."),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Tentar ler de novo" }),
    ).toBeInTheDocument();
  });
});
