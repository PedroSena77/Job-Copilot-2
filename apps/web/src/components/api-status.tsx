"use client";

import { useEffect, useState } from "react";

type DependencyStatus = {
  ok: boolean;
  latency_ms: number;
  error: string | null;
};
type Health = {
  status: "ok" | "degraded";
  checks: Record<string, DependencyStatus>;
};
type State =
  | { kind: "loading" }
  | { kind: "ok"; health: Health }
  | { kind: "offline" };

const LABELS: Record<string, string> = {
  database: "Banco de dados",
  redis: "Fila (Redis)",
  storage: "Armazenamento",
};

export function ApiStatus({ apiUrl }: { apiUrl: string }) {
  const [state, setState] = useState<State>({ kind: "loading" });

  useEffect(() => {
    const controller = new AbortController();
    fetch(`${apiUrl}/health`, { signal: controller.signal })
      .then(async (res) =>
        setState({ kind: "ok", health: (await res.json()) as Health }),
      )
      .catch((err: unknown) => {
        if (!(err instanceof DOMException && err.name === "AbortError")) {
          setState({ kind: "offline" });
        }
      });
    return () => controller.abort();
  }, [apiUrl]);

  return (
    <section
      aria-labelledby="api-status"
      className="rounded-xl border bg-card p-6"
    >
      <h2 id="api-status" className="mb-3 text-base font-semibold">
        Status do ambiente
      </h2>
      {state.kind === "loading" && (
        <p className="text-sm text-muted-foreground">Verificando…</p>
      )}
      {state.kind === "offline" && (
        <p
          role="status"
          className="rounded-lg bg-destructive p-3 text-sm text-destructive-foreground"
        >
          API indisponível. Rode <code>make dev</code> e confira os logs com{" "}
          <code>make logs</code>.
        </p>
      )}
      {state.kind === "ok" && (
        <ul className="flex flex-col gap-2 text-sm">
          {Object.entries(state.health.checks).map(([name, check]) => (
            <li key={name} className="flex items-center justify-between gap-4">
              <span>{LABELS[name] ?? name}</span>
              <span
                className={
                  check.ok
                    ? "rounded-md bg-success px-2 py-0.5 font-medium text-success-foreground"
                    : "rounded-md bg-destructive px-2 py-0.5 font-medium text-destructive-foreground"
                }
              >
                {check.ok ? `ok · ${check.latency_ms} ms` : "fora do ar"}
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
