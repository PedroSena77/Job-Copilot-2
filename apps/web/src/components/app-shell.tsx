"use client";

import { usePathname } from "next/navigation";
import type { ReactNode } from "react";

import { AppSidebar } from "@/components/app-sidebar";
import { AuthGuard } from "@/components/auth-guard";
import { OnboardingGate } from "@/components/onboarding-gate";
import { VerifyEmailBanner } from "@/components/verify-email-banner";

/** Telas públicas (login, cadastro etc.): têm layout próprio em app/(auth). */
export const PUBLIC_ROUTES = [
  "/login",
  "/cadastro",
  "/esqueci-senha",
  "/redefinir-senha",
  "/verificar-email",
  "/privacidade",
];

export function isPublicRoute(pathname: string): boolean {
  return PUBLIC_ROUTES.some(
    (r) => pathname === r || pathname.startsWith(`${r}/`),
  );
}

/** Demais telas: só para quem está logado, com menu lateral. */
export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  if (isPublicRoute(pathname)) return <>{children}</>;

  return (
    <AuthGuard>
      <div className="flex min-h-screen flex-col md:flex-row">
        <AppSidebar />
        <main className="min-w-0 flex-1 p-6 md:p-10">
          <OnboardingGate>
            <VerifyEmailBanner />
            {children}
          </OnboardingGate>
        </main>
      </div>
    </AuthGuard>
  );
}
