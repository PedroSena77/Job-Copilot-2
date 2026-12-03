import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { AuthGuard } from "@/components/auth-guard";
import { AuthProvider } from "@/components/auth-provider";
import { LoginForm, safeNext } from "@/components/auth/login-form";
import {
  RegisterForm,
  validatePassword,
} from "@/components/auth/register-form";

const replace = vi.fn();
let search = new URLSearchParams();

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace, push: vi.fn() }),
  useSearchParams: () => search,
  usePathname: () => "/candidaturas",
}));

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status });
}

/** fetch falso que responde por endereço; listas são consumidas em ordem. */
function routes(
  map: Record<string, Response | Response[]>,
  fallback = json(401, {}),
) {
  return vi.fn((url: string) => {
    const key = Object.keys(map).find((k) => url.endsWith(k));
    const entry = key ? map[key] : undefined;
    const res = Array.isArray(entry) ? entry.shift() : entry;
    return Promise.resolve((res ?? fallback).clone());
  });
}

const USER = {
  id: "1",
  email: "pessoa@example.com",
  full_name: "Pessoa",
  email_verified_at: null,
  ai_monthly_budget_usd: "5",
  created_at: "2026-12-03T00:00:00Z",
};

beforeEach(() => {
  replace.mockReset();
  search = new URLSearchParams();
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("regras de senha e redirecionamento", () => {
  it("exige 10 caracteres e confirmação igual", () => {
    expect(validatePassword("curta", "curta")).toMatch(/10 caracteres/);
    expect(validatePassword("senha-forte-1", "senha-forte-2")).toMatch(
      /não são iguais/,
    );
    expect(validatePassword("senha-forte-1", "senha-forte-1")).toBeNull();
  });

  it("só redireciona para caminhos internos", () => {
    expect(safeNext("/candidaturas")).toBe("/candidaturas");
    expect(safeNext("//site-malicioso.com")).toBe("/");
    expect(safeNext("https://site-malicioso.com")).toBe("/");
    expect(safeNext(null)).toBe("/");
  });
});

describe("LoginForm", () => {
  it("entra e volta para a página pedida", async () => {
    search = new URLSearchParams("next=/candidaturas");
    vi.stubGlobal(
      "fetch",
      routes({
        "/api/v1/auth/login": json(200, { user: USER }),
        "/oauth/providers": json(200, { providers: [] }),
      }),
    );
    const user = userEvent.setup();

    render(
      <AuthProvider>
        <LoginForm />
      </AuthProvider>,
    );
    await user.type(screen.getByLabelText("E-mail"), "pessoa@example.com");
    await user.type(screen.getByLabelText("Senha"), "senha-forte-123");
    await user.click(screen.getByRole("button", { name: "Entrar" }));

    await vi.waitFor(() =>
      expect(replace).toHaveBeenCalledWith("/candidaturas"),
    );
  });

  it("mostra a mensagem de erro da API", async () => {
    vi.stubGlobal(
      "fetch",
      routes({
        "/api/v1/auth/login": json(401, {
          detail: "E-mail ou senha incorretos.",
        }),
      }),
    );
    const user = userEvent.setup();
    render(
      <AuthProvider>
        <LoginForm />
      </AuthProvider>,
    );
    await user.type(screen.getByLabelText("E-mail"), "pessoa@example.com");
    await user.type(screen.getByLabelText("Senha"), "errada");
    await user.click(screen.getByRole("button", { name: "Entrar" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "E-mail ou senha incorretos.",
    );
    expect(replace).not.toHaveBeenCalled();
  });
});

describe("RegisterForm", () => {
  it("valida a senha antes de chamar a API e confirma o envio do e-mail", async () => {
    const fetchMock = routes({
      "/api/v1/auth/register": json(202, {
        message: "Enviamos um e-mail para você.",
      }),
      "/oauth/providers": json(200, { providers: [] }),
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    render(<RegisterForm />);

    await user.type(screen.getByLabelText("E-mail"), "pessoa@example.com");
    await user.type(screen.getByLabelText("Senha"), "curta");
    await user.type(screen.getByLabelText("Repita a senha"), "curta");
    await user.click(screen.getByRole("button", { name: "Criar conta" }));
    expect(
      screen.getByText("Use pelo menos 10 caracteres."),
    ).toBeInTheDocument();
    expect(
      fetchMock.mock.calls.some(([url]) => url.endsWith("/register")),
    ).toBe(false);

    await user.clear(screen.getByLabelText("Senha"));
    await user.clear(screen.getByLabelText("Repita a senha"));
    await user.type(screen.getByLabelText("Senha"), "senha-forte-123");
    await user.type(screen.getByLabelText("Repita a senha"), "senha-forte-123");
    await user.click(screen.getByRole("button", { name: "Criar conta" }));

    expect(await screen.findByRole("status")).toHaveTextContent(
      "Enviamos um e-mail para você.",
    );
  });
});

describe("AuthGuard", () => {
  it("manda para o login quem não está logado, lembrando a página", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(json(401, {})));
    render(
      <AuthProvider>
        <AuthGuard>
          <p>conteúdo privado</p>
        </AuthGuard>
      </AuthProvider>,
    );
    await vi.waitFor(() =>
      expect(replace).toHaveBeenCalledWith("/login?next=%2Fcandidaturas"),
    );
    expect(screen.queryByText("conteúdo privado")).not.toBeInTheDocument();
  });

  it("mostra o conteúdo para quem está logado", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(json(200, USER)));
    render(
      <AuthProvider>
        <AuthGuard>
          <p>conteúdo privado</p>
        </AuthGuard>
      </AuthProvider>,
    );
    expect(await screen.findByText("conteúdo privado")).toBeInTheDocument();
  });
});

describe("AppShell", () => {
  it("separa telas públicas das protegidas", async () => {
    const { isPublicRoute } = await import("@/components/app-shell");
    expect(isPublicRoute("/login")).toBe(true);
    expect(isPublicRoute("/verificar-email")).toBe(true);
    expect(isPublicRoute("/")).toBe(false);
    expect(isPublicRoute("/candidaturas")).toBe(false);
    expect(isPublicRoute("/loginx")).toBe(false);
  });
});

describe("Login com Google e GitHub", () => {
  it("mostra só os provedores configurados, levando a página de destino", async () => {
    search = new URLSearchParams("next=/fontes");
    vi.stubGlobal(
      "fetch",
      vi.fn((url: string) =>
        Promise.resolve(
          url.endsWith("/oauth/providers")
            ? json(200, { providers: ["google"] })
            : json(401, {}),
        ),
      ),
    );
    render(
      <AuthProvider>
        <LoginForm />
      </AuthProvider>,
    );
    const google = await screen.findByRole("link", {
      name: "Continuar com Google",
    });
    expect(google).toHaveAttribute(
      "href",
      expect.stringContaining(
        "/api/v1/auth/oauth/google/authorize?next=%2Ffontes",
      ),
    );
    expect(
      screen.queryByRole("link", { name: "Continuar com GitHub" }),
    ).not.toBeInTheDocument();
  });

  it("explica o erro devolvido pelo login social", async () => {
    search = new URLSearchParams("erro=email_nao_verificado");
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(json(401, {})));
    render(
      <AuthProvider>
        <LoginForm />
      </AuthProvider>,
    );
    expect(
      await screen.findByText(/não está verificado pelo provedor/),
    ).toBeInTheDocument();
  });
});
