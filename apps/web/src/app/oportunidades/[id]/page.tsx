"use client";

import { useParams } from "next/navigation";

import { JobReview } from "@/components/jobs/job-review";

export default function JobDetailPage() {
  const { id } = useParams<{ id: string }>();
  return <JobReview id={id} />;
}
