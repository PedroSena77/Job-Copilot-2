"use client";

import { useEffect, useState } from "react";

import { buttonVariants } from "@/components/ui/button";
import { api, API_URL } from "@/lib/api";
import type { components } from "@job-copilot/shared-types";

type Provider = components["schemas"]["OAuthProvider"];

const LABELS: Record<Provider, string> = {
  google: "Continuar com Google",
  github: "Continuar com GitHub",
};

/** Mensagens para os códigos que a API devolve em /login?erro=... */
export const OAUTH_ERRORS: Record<string, string> = {
  cancelado: "Login cancelado. Tente de novo ou use e-mail e senha.",
  sessao_expirada: "A tentativa de login expirou. Tente de novo.",
  email_nao_verificado:
    "Seu e-mail nessa conta não está verificado pelo provedor. Verifique-o lá ou use e-mail e senha.",
  falha_provedor:
    "Não conseguimos falar com o provedor agora. Tente novamente em instantes.",
  provedor_indisponivel: "Esse tipo de login não está disponível.",
};

export function oauthUrl(provider: Provider, next: string): string {
  return `${API_URL}/api/v1/auth/oauth/${provider}/authorize?next=${encodeURIComponent(next)}`;
}

/** Só aparecem os provedores configurados na API (client id e secret preenchidos). */
export function OAuthButtons({ next = "/" }: { next?: string }) {
  const [providers, setProviders] = useState<Provider[]>([]);

  useEffect(() => {
    let active = true;
    api<{ providers: Provider[] }>("/api/v1/auth/oauth/providers")
      .then((res) => {
        if (active) setProviders(res.providers);
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, []);

  if (providers.length === 0) return null;

  return (
    <div className="flex flex-col gap-2">
      {providers.map((p) => (
        <a
          key={p}
          href={oauthUrl(p, next)}
          className={buttonVariants({ variant: "outline" })}
        >
          {LABELS[p]}
        </a>
      ))}
      <p className="flex items-center gap-3 text-xs text-muted-foreground before:h-px before:flex-1 before:bg-border after:h-px after:flex-1 after:bg-border">
        ou com e-mail
      </p>
    </div>
  );
}
