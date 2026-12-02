import { render, screen, within } from "@testing-library/react";
import { vi } from "vitest";

import { AppSidebar } from "@/components/app-sidebar";
import { ThemeProvider } from "@/components/theme-provider";
import { NAV_ITEMS } from "@/lib/nav";

vi.mock("next/navigation", () => ({ usePathname: () => "/candidaturas" }));

describe("AppSidebar", () => {
  it("lista todas as telas do produto", () => {
    render(
      <ThemeProvider>
        <AppSidebar />
      </ThemeProvider>,
    );
    const nav = screen.getByRole("navigation", { name: "Principal" });
    const links = within(nav).getAllByRole("link");
    expect(links.map((l) => l.textContent)).toEqual(NAV_ITEMS.map((i) => i.label));
  });

  it("marca a página atual com aria-current", () => {
    render(
      <ThemeProvider>
        <AppSidebar />
      </ThemeProvider>,
    );
    expect(screen.getByRole("link", { name: "Candidaturas" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    expect(screen.getByRole("link", { name: "Descobertas" })).not.toHaveAttribute("aria-current");
  });
});
