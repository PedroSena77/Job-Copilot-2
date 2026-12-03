import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = { title: "Privacidade" };

export default function PrivacySummaryPage() {
  return (
    <article className="flex flex-col gap-4 text-sm leading-relaxed">
      <h1 className="font-display text-2xl font-semibold">
        Como o Job Copilot trata seus dados
      </h1>
      <p className="rounded-lg bg-warning p-3 text-warning-foreground">
        Resumo em linguagem simples. Os textos completos dos termos de uso e da
        política de privacidade serão publicados antes do lançamento.
      </p>
      <ul className="flex list-disc flex-col gap-2 pl-5">
        <li>
          Guardamos o que você informa: conta, perfil, currículos, vagas e
          candidaturas.
        </li>
        <li>
          A IA só processa seus dados se você autorizar. Telefone, e-mail e
          documentos são mascarados antes do envio ao provedor de IA.
        </li>
        <li>
          Seus dados não são usados para treinar modelos sem autorização
          específica (desligada por padrão).
        </li>
        <li>
          Nada é enviado a empresas ou sites de vagas: você se candidata
          manualmente, pelo link original.
        </li>
        <li>
          Você pode baixar uma cópia de tudo ou excluir sua conta a qualquer
          momento, em Configurações.
        </li>
        <li>Cada autorização fica registrada com data e versão da política.</li>
      </ul>
      <Link href="/login">Voltar</Link>
    </article>
  );
}
