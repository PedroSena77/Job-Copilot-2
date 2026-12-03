"use client";

import Link from "next/link";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { FormAlert } from "@/components/ui/form";
import { api, ApiError } from "@/lib/api";
import type { TailoredChange, TailoredResume } from "@/lib/auth-types";
import { sourceHref } from "@/lib/matches";
import { CHANGE_LABELS, REVIEW_LABELS, shownText } from "@/lib/tailoring";
import { cn } from "@/lib/utils";

const STATUS_STYLE: Record<string, string> = {
  pending: "bg-muted text-muted-foreground",
  approved: "bg-success text-success-foreground",
  edited: "bg-accent text-accent-foreground",
  rejected: "bg-destructive text-destructive-foreground",
};

type Props = {
  change: TailoredChange;
  resumeId: string;
  onUpdated: (tr: TailoredResume) => void;
  compact?: boolean;
};

export function ChangeCard({
  change,
  resumeId,
  onUpdated,
  compact = false,
}: Props) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(shownText(change));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function review(action: "approve" | "reject" | "edit") {
    setBusy(true);
    setError(null);
    try {
      const body =
        action === "edit" ? { action, final_text: draft } : { action };
      onUpdated(
        await api<TailoredResume>(`/api/v1/tailored-changes/${change.id}`, {
          method: "PATCH",
          body,
        }),
      );
      setEditing(false);
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Não foi possível salvar.",
      );
    } finally {
      setBusy(false);
    }
  }

  const text = shownText(change);
  const rejected = change.review_status === "rejected";
  const flagged = change.flags.length > 0;

  return (
    <li
      className={cn(
        "flex flex-col gap-2 rounded-lg border p-3",
        flagged &&
          change.review_status === "pending" &&
          "border-warning-foreground/50 bg-warning/30",
      )}
      aria-label={text}
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        {editing ? (
          <div className="flex w-full flex-col gap-1.5">
            <label
              htmlFor={`edit-${change.id}`}
              className="text-sm font-medium"
            >
              Seu texto
            </label>
            <textarea
              id={`edit-${change.id}`}
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              className="min-h-20 rounded-lg border border-input bg-card p-3 text-sm"
            />
          </div>
        ) : (
          <p
            className={cn(
              "text-sm",
              compact && "font-medium",
              rejected && "text-muted-foreground line-through",
            )}
          >
            {text}
          </p>
        )}
        {!editing && (
          <span
            className={cn(
              "shrink-0 rounded-md px-2 py-0.5 text-xs font-medium",
              STATUS_STYLE[change.review_status],
            )}
          >
            {REVIEW_LABELS[change.review_status] ?? change.review_status}
          </span>
        )}
      </div>

      {!compact && change.original_text && change.original_text !== text && (
        <p className="text-xs text-muted-foreground">
          <span className="font-medium">Antes:</span> {change.original_text}
        </p>
      )}

      {flagged && (
        <ul
          className="flex flex-col gap-1 text-xs text-warning-foreground"
          aria-label="Alertas do verificador"
        >
          {change.flags.map((f) => (
            <li key={f.code}>⚠ {f.label}</li>
          ))}
        </ul>
      )}

      <p className="text-xs text-muted-foreground">
        {!compact &&
          `${CHANGE_LABELS[change.change_type] ?? change.change_type} · `}
        Fonte:{" "}
        {change.sources.map((s, i) => (
          <span key={s.id}>
            {i > 0 && ", "}
            <Link href={sourceHref(resumeId, s.id)}>{s.label}</Link>
          </span>
        ))}
      </p>

      {error && <FormAlert kind="error">{error}</FormAlert>}
      <div className="flex flex-wrap gap-2">
        {editing ? (
          <>
            <Button
              type="button"
              disabled={busy}
              onClick={() => review("edit")}
            >
              Salvar texto
            </Button>
            <Button
              type="button"
              variant="ghost"
              onClick={() => {
                setEditing(false);
                setDraft(text);
              }}
            >
              Cancelar
            </Button>
          </>
        ) : (
          <>
            {change.review_status !== "approved" && (
              <Button
                type="button"
                disabled={busy}
                onClick={() => review("approve")}
              >
                Aprovar
              </Button>
            )}
            <Button
              type="button"
              variant="outline"
              disabled={busy}
              onClick={() => setEditing(true)}
            >
              Editar
            </Button>
            {!rejected && (
              <Button
                type="button"
                variant="ghost"
                disabled={busy}
                onClick={() => review("reject")}
              >
                Rejeitar
              </Button>
            )}
          </>
        )}
      </div>
    </li>
  );
}
