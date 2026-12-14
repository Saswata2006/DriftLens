import { CalibrationLabView } from "@/features/calibration/CalibrationLabView";

export default async function CalibrationPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return <CalibrationLabView runId={id} />;
}
