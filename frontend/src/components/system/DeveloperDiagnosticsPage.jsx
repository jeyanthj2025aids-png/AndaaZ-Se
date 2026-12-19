import { ArrowLeft, Wrench } from "lucide-react";
import { BackendStatusCard } from "./BackendStatusCard";

export function DeveloperDiagnosticsPage({
  status,
  healthData,
  errorMessage,
  onRefreshHealth,
  onNavigateLanding,
  onNavigateStudio,
}) {
  return (
    <main className="min-h-[calc(100vh-4rem)] bg-canvas px-4 py-10 text-ink sm:px-6 lg:px-8">
      <div className="mx-auto max-w-4xl">
        <div className="mb-8 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <p className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-[0.18em] text-accent-dark">
              <Wrench className="h-3.5 w-3.5 text-accent" aria-hidden="true" />
              Developer Diagnostics
            </p>
            <h1 className="mt-2 font-serif text-3xl font-semibold tracking-tight text-ink">
              System &amp; Service Health
            </h1>
            <p className="mt-1.5 text-sm text-ink-muted">
              Internal runtime checks for storage, repository, and configured AI
              providers. Hidden from the customer-facing Studio.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <button
              type="button"
              onClick={onNavigateLanding}
              className="atelier-btn-secondary inline-flex items-center gap-1.5 rounded-full border border-border bg-surface px-4 py-2 text-xs font-semibold text-ink hover:bg-champagne/40"
            >
              <ArrowLeft className="h-3.5 w-3.5 text-accent" aria-hidden="true" />
              <span>Landing</span>
            </button>
            <button
              type="button"
              onClick={onNavigateStudio}
              className="atelier-btn-primary inline-flex items-center gap-1.5 rounded-full bg-forest px-4 py-2 text-xs font-semibold text-canvas hover:bg-forest-surface"
            >
              <span>Open Studio</span>
            </button>
          </div>
        </div>

        <BackendStatusCard
          status={status}
          healthData={healthData}
          errorMessage={errorMessage}
          onRefresh={onRefreshHealth}
        />
      </div>
    </main>
  );
}
