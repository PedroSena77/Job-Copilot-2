import type { ReactNode } from "react";

import type { NavItem } from "@/lib/nav";

export function PagePlaceholder({
  item,
  children,
}: {
  item: NavItem;
  children?: ReactNode;
}) {
  return (
    <div className="flex max-w-4xl flex-col gap-6">
      <header>
        <h1 className="font-display text-3xl font-semibold">{item.label}</h1>
        <p className="mt-2 text-sm text-muted-foreground">{item.description}</p>
      </header>
      <section className="rounded-xl border bg-card p-6">
        <p className="text-sm">
          Esta tela ganha conteúdo na <strong>fase {item.phase}</strong> do
          roteiro.
        </p>
      </section>
      {children}
    </div>
  );
}
