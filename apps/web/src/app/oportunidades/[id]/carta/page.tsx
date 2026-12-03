"use client";

import { useParams } from "next/navigation";

import { CoverLetterReview } from "@/components/tailoring/cover-letter-review";

export default function CoverLetterPage() {
  const { id } = useParams<{ id: string }>();
  return <CoverLetterReview jobId={id} />;
}
