import { vi } from "vitest";

import { api, ApiError, API_URL } from "@/lib/api";

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

afterEach(() => {
  vi.unstubAllGlobals();
  document.cookie = "jc_csrf=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/";
});

describe("api", () => {
  it("envia o token CSRF só em requisições que alteram dados", async () => {
    document.cookie = "jc_csrf=abc123; path=/";
    const fetchMock = vi.fn().mockResolvedValue(json(200, { ok: true }));
    vi.stubGlobal("fetch", fetchMock);

    await api("/api/v1/me");
    await api("/api/v1/auth/logout", { method: "POST" });

    const [, getInit] = fetchMock.mock.calls[0] as [string, RequestInit];
    const [, postInit] = fetchMock.mock.calls[1] as [string, RequestInit];
    expect(getInit.headers).not.toHaveProperty("X-CSRF-Token");
    expect(postInit.headers).toHaveProperty("X-CSRF-Token", "abc123");
    expect(postInit.credentials).toBe("include");
  });

  it("renova a sessão uma vez e repete a requisição após 401", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        json(401, { detail: "Faça login para continuar." }),
      )
      .mockResolvedValueOnce(json(200, { message: "Sessão renovada." }))
      .mockResolvedValueOnce(json(200, { email: "p@example.com" }));
    vi.stubGlobal("fetch", fetchMock);

    await expect(api("/api/v1/me")).resolves.toEqual({
      email: "p@example.com",
    });
    expect(fetchMock.mock.calls.map((c) => c[0])).toEqual([
      `${API_URL}/api/v1/me`,
      `${API_URL}/api/v1/auth/refresh`,
      `${API_URL}/api/v1/me`,
    ]);
  });

  it("não tenta renovar a sessão quando o login falha", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValue(json(401, { detail: "E-mail ou senha incorretos." }));
    vi.stubGlobal("fetch", fetchMock);

    await expect(
      api("/api/v1/auth/login", { method: "POST", body: {} }),
    ).rejects.toThrow("E-mail ou senha incorretos.");
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("traduz falha de rede e erros de validação em mensagens legíveis", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockRejectedValue(new TypeError("Failed to fetch")),
    );
    await expect(api("/api/v1/me")).rejects.toMatchObject({ status: 0 });

    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(json(422, { detail: [{ msg: "x" }] })),
    );
    const err = await api("/api/v1/auth/register", {
      method: "POST",
      body: {},
    }).catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect((err as ApiError).message).toBe("Confira os campos preenchidos.");
  });
});
