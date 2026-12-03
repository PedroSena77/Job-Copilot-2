import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { ThemeProvider } from "@/components/theme-provider";
import { ThemeToggle } from "@/components/theme-toggle";

function renderToggle() {
  return render(
    <ThemeProvider defaultTheme="light" enableSystem={false}>
      <ThemeToggle />
    </ThemeProvider>,
  );
}

describe("ThemeToggle", () => {
  beforeEach(() => {
    localStorage.clear();
    document.documentElement.className = "";
  });

  it("alterna entre claro e escuro e aplica a classe no <html>", async () => {
    const user = userEvent.setup();
    renderToggle();

    const button = await screen.findByRole("button", { name: "Modo escuro" });
    expect(button).toHaveAttribute("aria-pressed", "false");

    await user.click(button);

    expect(
      await screen.findByRole("button", { name: "Modo claro" }),
    ).toHaveAttribute("aria-pressed", "true");
    expect(document.documentElement).toHaveClass("dark");
  });

  it("salva a preferência no navegador", async () => {
    const user = userEvent.setup();
    renderToggle();
    await user.click(
      await screen.findByRole("button", { name: "Modo escuro" }),
    );
    expect(localStorage.getItem("jc-theme")).toBe("dark");
  });
});
