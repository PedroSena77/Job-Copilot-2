"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

import { api, ApiError } from "@/lib/api";
import type { MessageOut, User } from "@/lib/auth-types";

type AuthState =
  | { status: "loading"; user: null }
  | { status: "authenticated"; user: User }
  | { status: "unauthenticated"; user: null; redirectTo?: string };

type AuthContextValue = AuthState & {
  reload: () => Promise<void>;
  setUser: (user: User) => void;
  /** Encerra a sessão. `redirectTo` define para onde ir (padrão: login, lembrando a página). */
  logout: (redirectTo?: string) => Promise<void>;
};

async function fetchSession(): Promise<AuthState> {
  try {
    const user = await api<User>("/api/v1/me");
    return { status: "authenticated", user };
  } catch (err) {
    // 401 = não logado; falha de rede também cai para o login, com a mensagem de erro lá.
    if (!(err instanceof ApiError)) throw err;
    return { status: "unauthenticated", user: null };
  }
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AuthState>({
    status: "loading",
    user: null,
  });

  const reload = useCallback(async () => {
    setState(await fetchSession());
  }, []);

  useEffect(() => {
    let active = true;
    fetchSession().then((next) => {
      if (active) setState(next);
    });
    return () => {
      active = false;
    };
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({
      ...state,
      reload,
      setUser: (user) => setState({ status: "authenticated", user }),
      logout: async (redirectTo?: string) => {
        await api<MessageOut>("/api/v1/auth/logout", { method: "POST" }).catch(
          () => undefined,
        );
        setState({ status: "unauthenticated", user: null, redirectTo });
      },
    }),
    [state, reload],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth precisa estar dentro de <AuthProvider>");
  return ctx;
}
