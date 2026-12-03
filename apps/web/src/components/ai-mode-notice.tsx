import { FormAlert } from "@/components/ui/form";
import type { AIStatus } from "@/lib/auth-types";

/** Avisa quando a IA não está configurada ou quando é a simulada (gratuita, de demonstração). */
export function AIModeNotice({ status }: { status: AIStatus | null }) {
  if (!status) return null;
  if (!status.configured) {
    return (
      <FormAlert kind="error">
        A IA não está configurada neste ambiente. O envio funciona, mas a
        leitura automática vai falhar até alguém configurar o provedor (veja o
        README).
      </FormAlert>
    );
  }
  if (status.simulated) {
    return (
      <p
        role="note"
        className="rounded-lg bg-warning p-3 text-sm text-warning-foreground"
      >
        Modo de demonstração: a leitura usa uma <strong>IA simulada</strong>,
        gratuita e bem mais simples que a real. Serve para conhecer o fluxo;
        para resultados de verdade, configure o provedor de IA.
      </p>
    );
  }
  return null;
}
