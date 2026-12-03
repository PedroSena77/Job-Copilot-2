"use client";

import { useParams } from "next/navigation";

import { TailoredReview } from "@/components/tailoring/tailored-review";

export default function TailoredResumePage() {
  const { id } = useParams<{ id: string }>();
  return <TailoredReview jobId={id} />;
}
