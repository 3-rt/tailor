import { JobReview } from "@/components/review/job-review";

export default async function JobPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return <JobReview jobId={id} />;
}
