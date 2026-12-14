import { SliceDebuggerView } from "@/features/slices/SliceDebuggerView";

export default async function SlicesPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return <SliceDebuggerView runId={id} />;
}
