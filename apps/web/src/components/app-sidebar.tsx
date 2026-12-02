"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { ThemeToggle } from "@/components/theme-toggle";
import { NAV_ITEMS } from "@/lib/nav";
import { cn } from "@/lib/utils";

export function AppSidebar() {
  const pathname = usePathname();

  return (
    <aside className="flex w-full flex-col gap-1 border-b bg-sidebar p-4 md:min-h-screen md:w-60 md:shrink-0 md:border-r md:border-b-0">
      <Link href="/" className="px-3 pt-1 pb-4 font-display text-lg font-bold">
        Job Copilot
      </Link>
      <nav aria-label="Principal" className="flex flex-wrap gap-1 md:flex-col">
        {NAV_ITEMS.map((item) => {
          const active = pathname === item.href;
          return (
            <Link
              key={item.href}
              href={item.href}
              aria-current={active ? "page" : undefined}
              className={cn(
                "flex min-h-10 items-center rounded-lg px-3 text-sm",
                active
                  ? "bg-accent font-semibold text-accent-foreground"
                  : "text-muted-foreground hover:bg-secondary hover:text-foreground",
              )}
            >
              {item.label}
            </Link>
          );
        })}
      </nav>
      <div className="pt-4 md:mt-auto">
        <ThemeToggle />
      </div>
    </aside>
  );
}
