import { AlertCenterView } from "@/features/alerts/AlertCenterView";

export default async function AlertsPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return <AlertCenterView runId={id} />;
}
