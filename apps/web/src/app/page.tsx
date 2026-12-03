import { Discoveries } from "@/components/discovery/discoveries";

export default function HomePage() {
  return (
    <div className="flex max-w-4xl flex-col gap-6">
      <header>
        <h1 className="font-display text-3xl font-semibold">Descobertas</h1>
        <p className="mt-2 text-sm text-muted-foreground">
          Vagas que o app encontrou para você nas fontes públicas. Você decide
          quais levar adiante.
        </p>
      </header>
      <Discoveries />
    </div>
  );
}
