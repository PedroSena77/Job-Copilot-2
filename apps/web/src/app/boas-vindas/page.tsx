"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { useAuth } from "@/components/auth-provider";
import { useOnboarding } from "@/components/onboarding-gate";
import { ConsentList } from "@/components/settings/consent-list";
import { ProfileForm } from "@/components/settings/profile-form";
import { Button } from "@/components/ui/button";

export default function WelcomePage() {
  const router = useRouter();
  const { user } = useAuth();
  const { markComplete } = useOnboarding();
  const [step, setStep] = useState<1 | 2>(1);

  function finish() {
    router.replace("/");
  }

  return (
    <div className="flex max-w-2xl flex-col gap-6">
      <header>
        <p className="text-sm text-muted-foreground">Passo {step} de 2</p>
        <h1 className="font-display text-3xl font-semibold">
          {step === 1
            ? `Boas-vindas${user?.full_name ? `, ${user.full_name}` : ""}!`
            : "Seu perfil profissional"}
        </h1>
        <p className="mt-2 text-sm text-muted-foreground">
          {step === 1
            ? "Antes de começar, escolha como o Job Copilot pode usar seus dados. Você pode mudar isso depois em Configurações."
            : "Isso ajuda a priorizar vagas e calcular a aderência. Dá para completar ou mudar depois."}
        </p>
      </header>
      <section className="rounded-xl border bg-card p-6">
        {step === 1 ? (
          <ConsentList
            mode="onboarding"
            onSaved={(state) => {
              if (state.onboarding_complete) {
                markComplete();
                setStep(2);
              }
            }}
          />
        ) : (
          <div className="flex flex-col gap-4">
            <ProfileForm submitLabel="Salvar e começar" onSaved={finish} />
            <Button
              type="button"
              variant="ghost"
              className="self-start"
              onClick={finish}
            >
              Pular por enquanto
            </Button>
          </div>
        )}
      </section>
    </div>
  );
}
