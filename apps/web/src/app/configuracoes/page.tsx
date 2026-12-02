import type { Metadata } from "next";

import { PagePlaceholder } from "@/components/page-placeholder";
import { findNavItem } from "@/lib/nav";

const item = findNavItem("/configuracoes");

export const metadata: Metadata = { title: item.label };

export default function Page() {
  return <PagePlaceholder item={item} />;
}
