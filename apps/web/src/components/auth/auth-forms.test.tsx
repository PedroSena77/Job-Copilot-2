import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { AuthGuard } from "@/components/auth-guard";
import { AuthProvider } from "@/components/auth-provider";
import { LoginForm, safeNext } from "@/components/auth/login-form";
import { RegisterForm, validatePassword } from "@/components/auth/register-form";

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
    expect(validatePassword("senha-forte-1", "senha-forte-2")).toMatch(/não são iguais/);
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
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(json(401, { detail: "Faça login para continuar." })) // /me inicial
      .mockResolvedValueOnce(json(401, { detail: "Sua sessão expirou." })) // refresh
      .mockResolvedValueOnce(json(200, { user: USER })); // login
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();

    render(
      <AuthProvider>
        <LoginForm />
      </AuthProvider>,
    );
    await user.type(screen.getByLabelText("E-mail"), "pessoa@example.com");
    await user.type(screen.getByLabelText("Senha"), "senha-forte-123");
    await user.click(screen.getByRole("button", { name: "Entrar" }));

    await vi.waitFor(() => expect(replace).toHaveBeenCalledWith("/candidaturas"));
  });

  it("mostra a mensagem de erro da API", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValueOnce(json(401, {}))
        .mockResolvedValueOnce(json(401, {}))
        .mockResolvedValueOnce(json(401, { detail: "E-mail ou senha incorretos." })),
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

    expect(await screen.findByRole("alert")).toHaveTextContent("E-mail ou senha incorretos.");
    expect(replace).not.toHaveBeenCalled();
  });
});

describe("RegisterForm", () => {
  it("valida a senha antes de chamar a API e confirma o envio do e-mail", async () => {
    const fetchMock = vi.fn().mockResolvedValue(json(202, { message: "Enviamos um e-mail para você." }));
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    render(<RegisterForm />);

    await user.type(screen.getByLabelText("E-mail"), "pessoa@example.com");
    await user.type(screen.getByLabelText("Senha"), "curta");
    await user.type(screen.getByLabelText("Repita a senha"), "curta");
    await user.click(screen.getByRole("button", { name: "Criar conta" }));
    expect(screen.getByText("Use pelo menos 10 caracteres.")).toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalled();

    await user.clear(screen.getByLabelText("Senha"));
    await user.clear(screen.getByLabelText("Repita a senha"));
    await user.type(screen.getByLabelText("Senha"), "senha-forte-123");
    await user.type(screen.getByLabelText("Repita a senha"), "senha-forte-123");
    await user.click(screen.getByRole("button", { name: "Criar conta" }));

    expect(await screen.findByRole("status")).toHaveTextContent("Enviamos um e-mail para você.");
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
    await vi.waitFor(() => expect(replace).toHaveBeenCalledWith("/login?next=%2Fcandidaturas"));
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
