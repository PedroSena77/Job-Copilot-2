"use client";

import { usePathname, useRouter } from "next/navigation";
import {
  createContext,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

import { api } from "@/lib/api";
import type { ConsentState } from "@/lib/auth-types";

export const ONBOARDING_PATH = "/boas-vindas";

type Status = "loading" | "complete" | "pending";
const OnboardingContext = createContext<{
  status: Status;
  markComplete: () => void;
}>({
  status: "complete",
  markComplete: () => undefined,
});

export function useOnboarding() {
  return useContext(OnboardingContext);
}

/** Quem ainda não aceitou a versão vigente dos termos vai para a tela de boas-vindas. */
export function OnboardingGate({ children }: { children: ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [status, setStatus] = useState<Status>("loading");

  useEffect(() => {
    let active = true;
    api<ConsentState>("/api/v1/consents")
      .then((s) => {
        if (active) setStatus(s.onboarding_complete ? "complete" : "pending");
      })
      .catch(() => {
        if (active) setStatus("complete"); // falha de rede não prende a pessoa numa tela vazia
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (status === "pending" && pathname !== ONBOARDING_PATH)
      router.replace(ONBOARDING_PATH);
  }, [status, pathname, router]);

  const value = useMemo(
    () => ({ status, markComplete: () => setStatus("complete") }),
    [status],
  );

  if (
    status === "loading" ||
    (status === "pending" && pathname !== ONBOARDING_PATH)
  ) {
    return (
      <p role="status" className="p-10 text-sm text-muted-foreground">
        Carregando…
      </p>
    );
  }
  return (
    <OnboardingContext.Provider value={value}>
      {children}
    </OnboardingContext.Provider>
  );
}
