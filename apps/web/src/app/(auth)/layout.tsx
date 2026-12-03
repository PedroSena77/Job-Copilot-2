import Link from "next/link";
import type { ReactNode } from "react";

import { ThemeToggle } from "@/components/theme-toggle";

export default function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center gap-6 p-6">
      <Link href="/login" className="font-display text-2xl font-bold">
        Job Copilot
      </Link>
      <main className="w-full max-w-md rounded-xl border bg-card p-6 sm:p-8">
        {children}
      </main>
      <div className="w-44">
        <ThemeToggle />
      </div>
    </div>
  );
}
