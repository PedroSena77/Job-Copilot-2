"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { ItemCard, ItemForm } from "@/components/resumes/item-card";
import { Button } from "@/components/ui/button";
import { FormAlert } from "@/components/ui/form";
import { api, ApiError } from "@/lib/api";
import type {
  ResumeDetail,
  ResumeItem,
  ResumeItemType,
} from "@/lib/auth-types";
import {
  IN_PROGRESS,
  ITEM_TYPE_LABELS,
  ITEM_TYPE_ORDER,
  STATUS_LABELS,
} from "@/lib/resumes";

const POLL_MS = 1500;

export function ResumeReview({ id }: { id: string }) {
  const router = useRouter();
  const [resume, setResume] = useState<ResumeDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [adding, setAdding] = useState<ResumeItemType | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      setResume(await api<ResumeDetail>(`/api/v1/resumes/${id}`));
    } catch (err) {
      setError(
        err instanceof ApiError && err.status === 404
          ? "Currículo não encontrado."
          : "Não foi possível carregar.",
      );
    }
  }, [id]);

  useEffect(() => {
    let active = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const tick = async () => {
      try {
        const data = await api<ResumeDetail>(`/api/v1/resumes/${id}`);
        if (!active) return;
        setResume(data);
        if (IN_PROGRESS.has(data.status)) timer = setTimeout(tick, POLL_MS);
      } catch (err) {
        if (active) {
          setError(
            err instanceof ApiError && err.status === 404
              ? "Currículo não encontrado."
              : "Não foi possível carregar.",
          );
        }
      }
    };
    void tick();
    return () => {
      active = false;
      if (timer) clearTimeout(timer);
    };
  }, [id]);

  async function act(action: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Não foi possível concluir.",
      );
    } finally {
      setBusy(false);
    }
  }

  function replaceItem(updated: ResumeItem) {
    setResume(
      (r) =>
        r && {
          ...r,
          items: r.items.map((i) => (i.id === updated.id ? updated : i)),
        },
    );
  }

  if (!resume) {
    return error ? (
      <FormAlert kind="error">{error}</FormAlert>
    ) : (
      <p role="status">Carregando…</p>
    );
  }

  const pending = resume.items.filter((i) => !i.user_verified).length;
  const reading = IN_PROGRESS.has(resume.status);

  return (
    <div className="flex max-w-4xl flex-col gap-6">
      <Link href="/curriculos" className="text-sm">
        ← Meus currículos
      </Link>
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="font-display text-3xl font-semibold">
            {resume.title}
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            {STATUS_LABELS[resume.status] ?? resume.status}
            {resume.is_base && " · Currículo base"}
            {resume.ai_model &&
              ` · lido por ${resume.ai_simulated ? "IA simulada" : resume.ai_model}`}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {!resume.is_base && !reading && (
            <Button
              type="button"
              variant="outline"
              disabled={busy}
              onClick={() =>
                act(async () => {
                  await api(`/api/v1/resumes/${id}`, {
                    method: "PATCH",
                    body: { is_base: true },
                  });
                  await load();
                })
              }
            >
              Usar como base
            </Button>
          )}
          <Button
            type="button"
            variant="ghost"
            disabled={busy || reading}
            onClick={() =>
              act(async () => {
                await api(`/api/v1/resumes/${id}`, { method: "DELETE" });
                router.replace("/curriculos");
              })
            }
          >
            Excluir currículo
          </Button>
        </div>
      </header>

      {reading && (
        <p role="status" className="rounded-xl border bg-card p-6 text-sm">
          Lendo seu currículo com IA… isso costuma levar alguns segundos.
        </p>
      )}

      {resume.status === "failed" && (
        <div className="flex flex-col gap-3">
          <FormAlert kind="error">
            {resume.error ?? "Não foi possível ler o currículo."}
          </FormAlert>
          <Button
            type="button"
            variant="outline"
            className="self-start"
            disabled={busy}
            onClick={() =>
              act(async () => {
                await api(`/api/v1/resumes/${id}/extract`, { method: "POST" });
                await load();
              })
            }
          >
            Tentar ler de novo
          </Button>
        </div>
      )}

      {!reading && resume.status !== "failed" && (
        <>
          <p
            role="note"
            className="rounded-lg bg-accent p-3 text-sm text-accent-foreground"
          >
            Gerado por IA, revise antes de usar. Confirme cada item ou corrija o
            que estiver errado: só itens confirmados servem de fonte para
            análises e para o CV direcionado.
            {resume.ai_simulated &&
              " Este currículo foi lido pela IA simulada (demonstração)."}
          </p>
          {resume.review_notes.length > 0 && (
            <section
              aria-labelledby="revisar"
              className="rounded-xl border border-warning bg-warning p-4 text-sm text-warning-foreground"
            >
              <h2 id="revisar" className="font-semibold">
                Pontos para conferir
              </h2>
              <ul className="mt-2 list-disc pl-5">
                {resume.review_notes.map((note) => (
                  <li key={note}>{note}</li>
                ))}
              </ul>
            </section>
          )}

          {ITEM_TYPE_ORDER.map((type) => {
            const items = resume.items.filter((i) => i.type === type);
            return (
              <section
                key={type}
                aria-labelledby={`sec-${type}`}
                className="flex flex-col gap-3"
              >
                <div className="flex items-center justify-between gap-2">
                  <h2 id={`sec-${type}`} className="text-lg font-semibold">
                    {ITEM_TYPE_LABELS[type]}
                  </h2>
                  {adding !== type && (
                    <Button
                      type="button"
                      variant="ghost"
                      onClick={() => setAdding(type)}
                    >
                      Adicionar
                    </Button>
                  )}
                </div>
                {items.length === 0 && adding !== type && (
                  <p className="text-sm text-muted-foreground">
                    Nada encontrado nesta seção.
                  </p>
                )}
                {items.map((item) => (
                  <ItemCard
                    key={item.id}
                    item={item}
                    onChanged={replaceItem}
                    onDeleted={(deleted) =>
                      setResume(
                        (r) =>
                          r && {
                            ...r,
                            items: r.items.filter((i) => i.id !== deleted),
                          },
                      )
                    }
                  />
                ))}
                {adding === type && (
                  <div className="rounded-lg border p-4">
                    <ItemForm
                      type={type}
                      item={null}
                      submitLabel="Adicionar"
                      onCancel={() => setAdding(null)}
                      onSubmit={async (payload) => {
                        const created = await api<ResumeItem>(
                          `/api/v1/resumes/${id}/items`,
                          {
                            method: "POST",
                            body: { type, ...payload },
                          },
                        );
                        setResume(
                          (r) => r && { ...r, items: [...r.items, created] },
                        );
                        setAdding(null);
                      }}
                    />
                  </div>
                )}
              </section>
            );
          })}

          <footer className="flex flex-wrap items-center gap-3 rounded-xl border bg-card p-4">
            <p className="flex-1 text-sm">
              {pending === 0
                ? "Tudo confirmado."
                : `${pending} item(ns) ainda a revisar.`}
            </p>
            {!(pending === 0 && resume.status === "ready") && (
              <Button
                type="button"
                disabled={busy}
                onClick={() =>
                  act(async () => {
                    setResume(
                      await api<ResumeDetail>(`/api/v1/resumes/${id}/confirm`, {
                        method: "POST",
                      }),
                    );
                  })
                }
              >
                {pending === 0 ? "Marcar como pronto" : "Confirmar todos"}
              </Button>
            )}
          </footer>
        </>
      )}
      {error && <FormAlert kind="error">{error}</FormAlert>}
    </div>
  );
}
