import { NAV_ITEMS, findNavItem } from "@/lib/nav";

describe("navegação", () => {
  it("tem rotas únicas", () => {
    const hrefs = NAV_ITEMS.map((i) => i.href);
    expect(new Set(hrefs).size).toBe(hrefs.length);
  });

  it("falha alto para rota desconhecida", () => {
    expect(() => findNavItem("/nao-existe")).toThrow();
  });
});
