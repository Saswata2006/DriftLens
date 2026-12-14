import { DriftExplorerView } from "@/features/drift/DriftExplorerView";

export default async function DriftPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <DriftExplorerView runId={id} />;
}
