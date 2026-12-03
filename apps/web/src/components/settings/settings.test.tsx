import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { AuthGuard } from "@/components/auth-guard";
import { AuthProvider } from "@/components/auth-provider";
import { OnboardingGate } from "@/components/onboarding-gate";
import { DataSection } from "@/components/settings/account-sections";
import { ConsentList } from "@/components/settings/consent-list";
import { toProfileUpdate } from "@/components/settings/profile-form";
import { splitList } from "@/lib/labels";

const replace = vi.fn();
let pathname = "/";
vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace, push: vi.fn() }),
  usePathname: () => pathname,
  useSearchParams: () => new URLSearchParams(),
}));

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status });
}

const PURPOSES = [
  "terms",
  "ai_processing",
  "job_discovery",
  "email_alerts",
  "email_notifications",
  "model_training",
];
const STATE = {
  policy_version: "2026-12-v1",
  onboarding_complete: false,
  items: PURPOSES.map((p) => ({
    purpose: p,
    granted: false,
    required: p === "terms",
    policy_version: null,
    updated_at: null,
  })),
};
const USER = {
  id: "1",
  email: "pessoa@example.com",
  full_name: null,
  email_verified_at: null,
  ai_monthly_budget_usd: "5",
  created_at: "2026-12-03T00:00:00Z",
  has_password: true,
  linked_providers: [],
};

beforeEach(() => {
  replace.mockReset();
  pathname = "/";
});
afterEach(() => vi.unstubAllGlobals());

describe("perfil", () => {
  it("transforma o formulário no formato da API", () => {
    const form = new FormData();
    form.set("target_roles", "Dev Back-end, Engenheira de Dados, Dev Back-end");
    form.set("seniority", "mid");
    form.append("work_modes", "remote");
    form.append("work_modes", "hybrid");
    form.set("locations", "São Paulo\nCampinas");
    form.set("industries", "");
    const out = toProfileUpdate(form, [
      { language: "Inglês", level: "Avançado" },
      { language: "  ", level: "" },
    ]);
    expect(out).toEqual({
      target_roles: ["Dev Back-end", "Engenheira de Dados"],
      seniority: "mid",
      locations: ["São Paulo", "Campinas"],
      work_modes: ["remote", "hybrid"],
      industries: [],
      languages: [{ language: "Inglês", level: "Avançado" }],
    });
    expect(splitList(" a , ,b ")).toEqual(["a", "b"]);
  });
});

describe("ConsentList (boas-vindas)", () => {
  it("exige o aceite dos termos e envia só as escolhas", async () => {
    const fetchMock = vi.fn((url: string, init?: RequestInit) =>
      Promise.resolve(
        init?.method === "PUT"
          ? json(200, { ...STATE, onboarding_complete: true })
          : json(200, STATE),
      ),
    );
    vi.stubGlobal("fetch", fetchMock);
    const onSaved = vi.fn();
    const user = userEvent.setup();
    render(<ConsentList mode="onboarding" onSaved={onSaved} />);

    await user.click(await screen.findByRole("button", { name: "Continuar" }));
    expect(screen.getByText(/aceite os termos/)).toBeInTheDocument();
    expect(
      fetchMock.mock.calls.some(([, init]) => init?.method === "PUT"),
    ).toBe(false);

    await user.click(
      screen.getByRole("checkbox", { name: /Aceito os termos/ }),
    );
    await user.click(
      screen.getByRole("checkbox", { name: /Processar meus currículos/ }),
    );
    await user.click(screen.getByRole("button", { name: "Continuar" }));

    await vi.waitFor(() => expect(onSaved).toHaveBeenCalled());
    const put = fetchMock.mock.calls.find(([, init]) => init?.method === "PUT");
    const body = JSON.parse(String(put?.[1]?.body)) as {
      items: { purpose: string; granted: boolean }[];
    };
    expect(body.items.find((i) => i.purpose === "terms")?.granted).toBe(true);
    expect(body.items.find((i) => i.purpose === "ai_processing")?.granted).toBe(
      true,
    );
    expect(
      body.items.find((i) => i.purpose === "model_training")?.granted,
    ).toBe(false);
  });
});

describe("OnboardingGate", () => {
  it("leva para as boas-vindas quem ainda não aceitou os termos", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(json(200, STATE)));
    render(
      <OnboardingGate>
        <p>painel</p>
      </OnboardingGate>,
    );
    await vi.waitFor(() =>
      expect(replace).toHaveBeenCalledWith("/boas-vindas"),
    );
    expect(screen.queryByText("painel")).not.toBeInTheDocument();
  });

  it("libera o app depois do aceite", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValue(json(200, { ...STATE, onboarding_complete: true })),
    );
    render(
      <OnboardingGate>
        <p>painel</p>
      </OnboardingGate>,
    );
    expect(await screen.findByText("painel")).toBeInTheDocument();
    expect(replace).not.toHaveBeenCalled();
  });
});

describe("Excluir conta", () => {
  it("pede senha e a palavra EXCLUIR, e sai da conta ao final", async () => {
    const fetchMock = vi.fn((url: string, init?: RequestInit) => {
      if (url.endsWith("/api/v1/me") && init?.method === "DELETE") {
        return Promise.resolve(json(200, { message: "ok" }));
      }
      if (url.endsWith("/api/v1/me")) return Promise.resolve(json(200, USER));
      return Promise.resolve(json(200, { message: "ok" }));
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    render(
      <AuthProvider>
        <AuthGuard>
          <DataSection />
        </AuthGuard>
      </AuthProvider>,
    );

    await user.click(
      await screen.findByRole("button", { name: "Quero excluir minha conta" }),
    );
    await user.type(screen.getByLabelText("Sua senha"), "senha-forte-123");
    await user.type(
      screen.getByLabelText("Digite EXCLUIR para confirmar"),
      "EXCLUIR",
    );
    await user.click(
      screen.getByRole("button", { name: "Excluir definitivamente" }),
    );

    await vi.waitFor(() =>
      expect(replace).toHaveBeenCalledWith("/login?motivo=conta-excluida"),
    );
    const del = fetchMock.mock.calls.find(
      ([, init]) => init?.method === "DELETE",
    );
    expect(JSON.parse(String(del?.[1]?.body))).toEqual({
      confirmation: "EXCLUIR",
      password: "senha-forte-123",
      confirm_email: null,
    });
  });
});
