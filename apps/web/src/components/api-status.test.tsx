import { render, screen } from "@testing-library/react";
import { vi } from "vitest";

import { ApiStatus } from "@/components/api-status";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("ApiStatus", () => {
  it("mostra cada dependência com seu estado", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            status: "degraded",
            checks: {
              database: { ok: true, latency_ms: 4, error: null },
              storage: {
                ok: false,
                latency_ms: 2000,
                error: "EndpointConnectionError",
              },
            },
          }),
          { status: 503 },
        ),
      ),
    );

    render(<ApiStatus apiUrl="http://api.test" />);

    expect(await screen.findByText("Banco de dados")).toBeInTheDocument();
    expect(screen.getByText("ok · 4 ms")).toBeInTheDocument();
    expect(screen.getByText("Armazenamento")).toBeInTheDocument();
    expect(screen.getByText("fora do ar")).toBeInTheDocument();
    expect(fetch).toHaveBeenCalledWith(
      "http://api.test/health",
      expect.anything(),
    );
  });

  it("avisa quando a API não responde", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockRejectedValue(new TypeError("Failed to fetch")),
    );
    render(<ApiStatus apiUrl="http://api.test" />);
    expect(await screen.findByRole("status")).toHaveTextContent(
      "API indisponível",
    );
  });
});
