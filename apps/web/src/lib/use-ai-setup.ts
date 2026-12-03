"use client";

import { useEffect, useState } from "react";

import { api } from "@/lib/api";
import type { AIStatus, ConsentState } from "@/lib/auth-types";

/** Estado da IA no ambiente e se a pessoa autorizou o uso de IA (consentimento). */
export function useAISetup(): {
  status: AIStatus | null;
  allowed: boolean | null;
} {
  const [status, setStatus] = useState<AIStatus | null>(null);
  const [allowed, setAllowed] = useState<boolean | null>(null);

  useEffect(() => {
    let active = true;
    Promise.all([
      api<AIStatus>("/api/v1/ai/status"),
      api<ConsentState>("/api/v1/consents"),
    ])
      .then(([s, consents]) => {
        if (!active) return;
        setStatus(s);
        setAllowed(
          consents.items.some(
            (i) => i.purpose === "ai_processing" && i.granted,
          ),
        );
      })
      .catch(() => {
        if (active) setAllowed(true); // a API devolve a mensagem certa no envio
      });
    return () => {
      active = false;
    };
  }, []);

  return { status, allowed };
}
