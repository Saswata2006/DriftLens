import { ModelPerformanceView } from "@/features/performance/ModelPerformanceView";

export default async function PerformancePage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return <ModelPerformanceView runId={id} />;
}
