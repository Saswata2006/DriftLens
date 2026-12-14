import React from "react";
import Link from "next/link";
import { Compass } from "lucide-react";
import { EmptyState } from "@/components/shared/EmptyState";
import { PageHeader } from "@/components/shared/PageHeader";
import { Button } from "@/components/ui/Button";

export function PhaseScaffold({
  title,
  description,
  phaseLabel = "Scheduled for Phase B/C",
  runId,
}: {
  title: string;
  description: string;
  phaseLabel?: string;
  runId?: string;
}) {
  return (
    <div className="space-y-6">
      <PageHeader
        title={title}
        description={description}
        badge={
          <span className="rounded border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2 py-0.5 text-xs font-mono-tech text-[var(--text-secondary)]">
            {phaseLabel}
          </span>
        }
      />
      <EmptyState
        icon={<Compass className="h-5 w-5" aria-hidden="true" />}
        title={`${title} — Foundation Scaffold`}
        description={
          runId
            ? `Run ${runId} is selected. Interactive analytical visualizations and controls for ${title} will be implemented in the next phase.`
            : `This route scaffold is wired into the DriftLens application shell. Full interactive workflows for ${title} will be implemented in the next phase.`
        }
        actions={
          <Link href="/">
            <Button variant="secondary" size="sm">
              Return to Overview
            </Button>
          </Link>
        }
      />
    </div>
  );
}
