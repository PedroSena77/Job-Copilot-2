import type { Metadata } from "next";
import type { ReactNode } from "react";

import { AppSidebar } from "@/components/app-sidebar";
import { ThemeProvider } from "@/components/theme-provider";

// Fontes empacotadas no app (sem requisição a serviços externos).
import "@fontsource-variable/inter";
import "@fontsource-variable/space-grotesk";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "Job Copilot", template: "%s · Job Copilot" },
  description: "Descubra, analise e prepare candidaturas com rastreabilidade.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="pt-BR" suppressHydrationWarning>
      <body className="font-sans antialiased">
        <ThemeProvider>
          <div className="flex min-h-screen flex-col md:flex-row">
            <AppSidebar />
            <main className="min-w-0 flex-1 p-6 md:p-10">{children}</main>
          </div>
        </ThemeProvider>
      </body>
    </html>
  );
}
