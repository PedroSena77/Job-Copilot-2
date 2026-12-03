import type { Metadata } from "next";
import type { ReactNode } from "react";

import {
  AccountSection,
  DataSection,
} from "@/components/settings/account-sections";
import { ConsentList } from "@/components/settings/consent-list";
import { ContactForm } from "@/components/settings/contact-form";
import { ProfileForm } from "@/components/settings/profile-form";

export const metadata: Metadata = { title: "Configurações" };

function Section({
  id,
  title,
  description,
  children,
}: {
  id: string;
  title: string;
  description: string;
  children: ReactNode;
}) {
  return (
    <section aria-labelledby={id} className="rounded-xl border bg-card p-6">
      <h2 id={id} className="text-lg font-semibold">
        {title}
      </h2>
      <p className="mt-1 mb-5 text-sm text-muted-foreground">{description}</p>
      {children}
    </section>
  );
}

export default function SettingsPage() {
  return (
    <div className="flex max-w-3xl flex-col gap-6">
      <header>
        <h1 className="font-display text-3xl font-semibold">Configurações</h1>
        <p className="mt-2 text-sm text-muted-foreground">
          Sua conta, seu perfil profissional e o controle dos seus dados.
        </p>
      </header>
      <Section
        id="conta"
        title="Conta"
        description="Como você aparece no app e as formas de entrar."
      >
        <AccountSection />
      </Section>
      <Section
        id="perfil"
        title="Perfil profissional"
        description="Usado para priorizar vagas e calcular a aderência. Você pode mudar quando quiser."
      >
        <ProfileForm />
      </Section>
      <Section
        id="contato"
        title="Dados de contato para o CV"
        description="Vão no topo do CV que você exporta. Ficam só no app e no arquivo: nunca são enviados à IA."
      >
        <ContactForm />
      </Section>
      <Section
        id="privacidade"
        title="Privacidade"
        description="Você decide como seus dados são usados. Cada mudança fica registrada com data e versão da política."
      >
        <ConsentList mode="settings" />
      </Section>
      <Section
        id="dados"
        title="Seus dados"
        description="Baixe uma cópia ou apague tudo."
      >
        <DataSection />
      </Section>
    </div>
  );
}
