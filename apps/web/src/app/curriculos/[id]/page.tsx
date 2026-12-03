"use client";

import { useParams } from "next/navigation";

import { ResumeReview } from "@/components/resumes/resume-review";

export default function ResumeDetailPage() {
  const { id } = useParams<{ id: string }>();
  return <ResumeReview id={id} />;
}
