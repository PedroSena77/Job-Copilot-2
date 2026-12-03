import type { ComponentProps, ReactNode } from "react";

import { cn } from "@/lib/utils";

export function Field({
  id,
  label,
  hint,
  error,
  ...props
}: ComponentProps<"input"> & {
  id: string;
  label: string;
  hint?: string;
  error?: string;
}) {
  const describedBy = [hint && `${id}-hint`, error && `${id}-error`]
    .filter(Boolean)
    .join(" ");
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="text-sm font-medium">
        {label}
      </label>
      <input
        id={id}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy || undefined}
        className={cn(
          "min-h-10 rounded-lg border border-input bg-card px-3 text-sm",
          error && "border-destructive-foreground",
        )}
        {...props}
      />
      {hint && (
        <p id={`${id}-hint`} className="text-xs text-muted-foreground">
          {hint}
        </p>
      )}
      {error && (
        <p id={`${id}-error`} className="text-xs text-destructive-foreground">
          {error}
        </p>
      )}
    </div>
  );
}

export function FormAlert({
  kind,
  children,
}: {
  kind: "error" | "success";
  children: ReactNode;
}) {
  return (
    <p
      role={kind === "error" ? "alert" : "status"}
      className={cn(
        "rounded-lg p-3 text-sm",
        kind === "error"
          ? "bg-destructive text-destructive-foreground"
          : "bg-success text-success-foreground",
      )}
    >
      {children}
    </p>
  );
}

export function SelectField({
  id,
  label,
  options,
  ...props
}: ComponentProps<"select"> & {
  id: string;
  label: string;
  options: readonly (readonly [string, string])[];
}) {
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="text-sm font-medium">
        {label}
      </label>
      <select
        id={id}
        className="min-h-10 rounded-lg border border-input bg-card px-3 text-sm"
        {...props}
      >
        {options.map(([value, text]) => (
          <option key={value} value={value}>
            {text}
          </option>
        ))}
      </select>
    </div>
  );
}
