export type NavItem = {
  href: string;
  label: string;
  /** Fase do roteiro (docs/kickoff-prompt.md) em que a tela ganha conteúdo real. */
  phase: string;
  description: string;
};

export const NAV_ITEMS: readonly NavItem[] = [
  {
    href: "/",
    label: "Descobertas",
    phase: "8",
    description:
      "Vagas novas das suas buscas salvas, do catálogo de empresas e dos alertas por e-mail.",
  },
  {
    href: "/oportunidades",
    label: "Oportunidades",
    phase: "5–6",
    description:
      "Vagas importadas, com score de aderência explicável e lacunas.",
  },
  {
    href: "/curriculos",
    label: "Currículos",
    phase: "4 e 7",
    description:
      "CV base verificado e versões direcionadas, com revisão e compatibilidade com ATS.",
  },
  {
    href: "/candidaturas",
    label: "Candidaturas",
    phase: "9",
    description: "Pipeline com status, eventos e lembretes de follow-up.",
  },
  {
    href: "/dashboard",
    label: "Dashboard",
    phase: "9",
    description: "Funil, taxa de resposta, entrevistas e prioridades.",
  },
  {
    href: "/fontes",
    label: "Fontes de vagas",
    phase: "8",
    description: "Buscas salvas, alertas por e-mail e empresas acompanhadas.",
  },
  {
    href: "/configuracoes",
    label: "Configurações",
    phase: "3",
    description:
      "Conta, consentimentos, privacidade, exportação e exclusão de dados.",
  },
];

export function findNavItem(href: string): NavItem {
  const item = NAV_ITEMS.find((i) => i.href === href);
  if (!item) throw new Error(`Rota sem item de navegação: ${href}`);
  return item;
}
