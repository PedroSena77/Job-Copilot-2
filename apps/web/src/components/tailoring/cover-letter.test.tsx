import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import {
  CoverLetterReview,
  wordsHint,
} from "@/components/tailoring/cover-letter-review";
import type { CoverLetter } from "@/lib/auth-types";

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status });
}

const JOB = {
  id: "j1",
  title: "Desenvolvedor(a) Python Pleno",
  company: "Lumen Analytics",
};

const LETTER: CoverLetter = {
  id: "l1",
  created_at: "2026-12-03T18:00:00Z",
  job_id: "j1",
  resume_id: "r1",
  status: "draft",
  paragraphs: [
    {
      sentences: [
        {
          id: "s1",
          text: "Escrevo para me candidatar à vaga de Desenvolvedor(a) Python Pleno.",
          original_text: null,
          kind: "connective",
          flags: [],
          review_status: "pending",
          sources: [],
        },
        {
          id: "s2",
          text: "Sou apaixonado por tecnologia.",
          original_text: null,
          kind: "connective",
          flags: [
            {
              code: "generic_claim",
              label:
                "Frase genérica ou motivação pessoal que o CV não sustenta",
            },
          ],
          review_status: "pending",
          sources: [],
        },
      ],
    },
    {
      sentences: [
        {
          id: "s3",
          text: "Como Desenvolvedora Back-end na Lumen Analytics, desenvolveu a API de conciliação.",
          original_text: null,
          kind: "fact",
          flags: [],
          review_status: "pending",
          sources: [
            { id: "i1", label: "Desenvolvedora Back-end · Lumen Analytics" },
          ],
        },
      ],
    },
  ],
  rejected: [
    {
      section: "letter",
      text: "Minha pretensão é R$ 15 mil.",
      reason: "fala de salário (fica fora da carta)",
    },
  ],
  questions: ["Você tem experiência com Kafka?"],
  text: "Escrevo para me candidatar…",
  text_edited: false,
  text_flags: [],
  word_count: 42,
  pending: 3,
  flagged_pending: 1,
  exports: [],
  contact_ready: true,
  ai_simulated: false,
  prompt_version: "v1",
  stale: false,
};

afterEach(() => vi.unstubAllGlobals());

it("avisa sobre o tamanho da carta", () => {
  expect(wordsHint(42)).toBe("42 palavras (o ideal é 150 a 250)");
  expect(wordsHint(200)).toBe("200 palavras");
  expect(wordsHint(300)).toMatch(/está longa/);
});

it("mostra frases de ligação, fatos com fonte, alertas, barradas e perguntas", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string) =>
      Promise.resolve(json(200, url.endsWith("/cover-letter") ? LETTER : JOB)),
    ),
  );
  render(<CoverLetterReview jobId="j1" />);
  const connective = await screen.findByRole("listitem", {
    name: /Escrevo para me candidatar/,
  });
  expect(within(connective).getByText(/Frase de ligação/)).toBeInTheDocument();
  const fact = screen.getByRole("listitem", {
    name: /Lumen Analytics, desenvolveu/,
  });
  expect(
    within(fact).getByRole("link", { name: /Lumen Analytics/ }),
  ).toHaveAttribute("href", "/curriculos/r1#item-i1");
  const generic = screen.getByRole("listitem", {
    name: "Sou apaixonado por tecnologia.",
  });
  expect(within(generic).getByText(/Frase genérica/)).toBeInTheDocument();
  expect(screen.getByText("Minha pretensão é R$ 15 mil.")).toBeInTheDocument();
  expect(
    screen.getByText("Você tem experiência com Kafka?"),
  ).toBeInTheDocument();
  expect(
    screen.queryByRole("heading", { name: "Texto final" }),
  ).not.toBeInTheDocument(); // só depois da revisão
  expect(screen.getByText(/Fica liberado quando/)).toBeInTheDocument();
});

it("depois da revisão, edita o texto inteiro e copia", async () => {
  const approved: CoverLetter = {
    ...LETTER,
    status: "approved",
    pending: 0,
    flagged_pending: 0,
    text: "Texto aprovado.",
  };
  const calls: unknown[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string, init?: RequestInit) => {
      if (init?.method === "PUT") {
        const body = JSON.parse(String(init.body)) as { text: string };
        calls.push(body);
        return Promise.resolve(
          json(200, {
            ...approved,
            text: body.text,
            text_edited: true,
            text_flags: [
              {
                code: "seniority_claim",
                label:
                  "Afirma liderança ou senioridade que as fontes não mostram",
              },
            ],
          }),
        );
      }
      return Promise.resolve(
        json(200, url.endsWith("/cover-letter") ? approved : JOB),
      );
    }),
  );
  const user = userEvent.setup();
  const writeText = vi.fn(() => Promise.resolve());
  Object.defineProperty(navigator, "clipboard", {
    value: { writeText },
    configurable: true,
  });
  render(<CoverLetterReview jobId="j1" />);

  const box = await screen.findByLabelText("Texto final da carta");
  await user.clear(box);
  await user.type(box, "Liderei a equipe.");
  await user.click(screen.getByRole("button", { name: "Salvar texto" }));
  expect(await screen.findByText(/Afirma liderança/)).toBeInTheDocument();
  expect(calls).toEqual([{ text: "Liderei a equipe." }]);
  expect(
    screen.getByRole("button", { name: "Voltar às frases aprovadas" }),
  ).toBeInTheDocument();

  await user.click(screen.getByRole("button", { name: "Copiar texto" }));
  expect(writeText).toHaveBeenCalledWith("Liderei a equipe.");
  expect(await screen.findByText(/Texto copiado/)).toBeInTheDocument();
});
