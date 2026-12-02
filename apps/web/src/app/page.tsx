import { ApiStatus } from "@/components/api-status";
import { PagePlaceholder } from "@/components/page-placeholder";
import { findNavItem } from "@/lib/nav";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export default function HomePage() {
  return (
    <PagePlaceholder item={findNavItem("/")}>
      <ApiStatus apiUrl={API_URL} />
    </PagePlaceholder>
  );
}
