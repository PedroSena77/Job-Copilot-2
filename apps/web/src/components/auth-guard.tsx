"use client";

import { usePathname, useRouter } from "next/navigation";
import { useEffect, type ReactNode } from "react";

import { useAuth } from "@/components/auth-provider";

/** Só mostra o conteúdo para quem está logado; os demais vão para /login (e voltam depois). */
export function AuthGuard({ children }: { children: ReactNode }) {
  const auth = useAuth();
  const { status } = auth;
  const redirectTo =
    auth.status === "unauthenticated" ? auth.redirectTo : undefined;
  const router = useRouter();
  const pathname = usePathname();

  useEffect(() => {
    if (status === "unauthenticated") {
      router.replace(
        redirectTo ?? `/login?next=${encodeURIComponent(pathname)}`,
      );
    }
  }, [status, router, pathname, redirectTo]);

  if (status !== "authenticated") {
    return (
      <p role="status" className="p-10 text-sm text-muted-foreground">
        Carregando…
      </p>
    );
  }
  return <>{children}</>;
}
