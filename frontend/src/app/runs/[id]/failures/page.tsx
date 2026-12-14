import { SilentFailureInspectorView } from "@/features/failures/SilentFailureInspectorView";

export default async function SilentFailuresPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return <SilentFailureInspectorView runId={id} />;
}
