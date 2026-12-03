/**
 * Cliente da API. Sessão em cookies httpOnly (o JS não vê os tokens);
 * o cookie jc_csrf é repetido no header X-CSRF-Token nas requisições que alteram dados.
 */

export const API_URL =
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

const CSRF_COOKIE = "jc_csrf";
const SAFE_METHODS = new Set(["GET", "HEAD", "OPTIONS"]);
// Rotas em que um 401 é resposta esperada e não deve disparar renovação de sessão.
const NO_REFRESH = [
  "/api/v1/auth/login",
  "/api/v1/auth/refresh",
  "/api/v1/auth/register",
];

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
    /** `detail` bruto da API, quando ela manda dados além da mensagem (ex.: id da vaga repetida). */
    public readonly detail?: unknown,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

type Json = Record<string, unknown> | unknown[];

export function readCookie(name: string): string | undefined {
  if (typeof document === "undefined") return undefined;
  const match = document.cookie
    .split("; ")
    .find((c) => c.startsWith(`${name}=`));
  return match ? decodeURIComponent(match.slice(name.length + 1)) : undefined;
}

function errorMessage(status: number, body: unknown): string {
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return detail;
  const nested = (detail as { message?: unknown } | null | undefined)?.message;
  if (typeof nested === "string") return nested;
  if (status === 422) return "Confira os campos preenchidos.";
  if (status >= 500)
    return "Algo deu errado do nosso lado. Tente novamente em instantes.";
  return "Não foi possível concluir. Tente novamente.";
}

type Body = Json | FormData;

async function send(
  path: string,
  method: string,
  body?: Body,
): Promise<Response> {
  const headers: Record<string, string> = {};
  const isForm = typeof FormData !== "undefined" && body instanceof FormData;
  if (body !== undefined && !isForm)
    headers["Content-Type"] = "application/json";
  if (!SAFE_METHODS.has(method)) {
    const csrf = readCookie(CSRF_COOKIE);
    if (csrf) headers["X-CSRF-Token"] = csrf;
  }
  return fetch(`${API_URL}${path}`, {
    method,
    credentials: "include",
    headers,
    body: body === undefined ? undefined : isForm ? body : JSON.stringify(body),
  });
}

let refreshing: Promise<boolean> | null = null;

/** Renova a sessão uma vez, mesmo se várias requisições falharem ao mesmo tempo. */
function refreshSession(): Promise<boolean> {
  refreshing ??= send("/api/v1/auth/refresh", "POST")
    .then((r) => r.ok)
    .catch(() => false)
    .finally(() => {
      refreshing = null;
    });
  return refreshing;
}

export async function api<T>(
  path: string,
  options: { method?: string; body?: Body } = {},
): Promise<T> {
  const method = options.method ?? "GET";
  let res: Response;
  try {
    res = await send(path, method, options.body);
    if (
      res.status === 401 &&
      !NO_REFRESH.includes(path) &&
      (await refreshSession())
    ) {
      res = await send(path, method, options.body);
    }
  } catch {
    throw new ApiError(
      0,
      "Sem conexão com o servidor. Verifique se a API está no ar.",
    );
  }
  const data: unknown = await res.json().catch(() => null);
  if (!res.ok)
    throw new ApiError(
      res.status,
      errorMessage(res.status, data),
      (data as { detail?: unknown } | null)?.detail,
    );
  return data as T;
}

/** Baixa um arquivo da API (com a mesma renovação de sessão) e oferece para salvar. */
export async function downloadFile(
  path: string,
  fileName: string,
): Promise<void> {
  let res = await send(path, "GET");
  if (res.status === 401 && (await refreshSession()))
    res = await send(path, "GET");
  if (!res.ok)
    throw new ApiError(
      res.status,
      errorMessage(res.status, await res.json().catch(() => null)),
    );
  const url = URL.createObjectURL(await res.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = fileName;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}
