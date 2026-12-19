import { RefreshCw, AlertCircle, CheckCircle2 } from "lucide-react";

const MODULE_LABELS = {
  storage: "Storage",
  repository: "Repository",
  ai_provider: "Vision & LLM",
  stt_provider: "Speech-to-Text",
};

export function BackendStatusCard({
  status,
  healthData,
  errorMessage,
  onRefresh,
}) {
  const isLoading = status === "loading";
  const isConnected = status === "connected" && healthData;

  return (
    <section
      aria-labelledby="backend-status-heading"
      className="rounded-3xl border border-border bg-surface p-6 text-ink shadow-editorial sm:p-8"
    >
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.18em] text-accent-dark">
            System Health
          </p>
          <h2
            id="backend-status-heading"
            className="mt-1 font-serif text-xl font-semibold text-ink"
          >
            Backend Service Connection
          </h2>
          <p className="mt-1 text-sm text-ink-muted">
            Live verification against{" "}
            <code className="rounded bg-surface-muted px-1.5 py-0.5 text-xs text-ink">
              GET /api/health
            </code>
          </p>
        </div>

        <button
          type="button"
          onClick={onRefresh}
          disabled={isLoading}
          className="atelier-btn-secondary inline-flex items-center justify-center gap-2 rounded-full border border-border bg-canvas px-4 py-2 text-sm font-semibold text-ink hover:border-accent/50 hover:bg-accent-soft/60 focus:outline-none focus:ring-2 focus:ring-accent/40 disabled:cursor-not-allowed disabled:opacity-60"
        >
          <RefreshCw
            className={`h-4 w-4 text-accent ${isLoading ? "animate-spin" : ""}`}
          />
          <span>{isLoading ? "Checking..." : "Refresh status"}</span>
        </button>
      </div>

      {status === "error" && (
        <div
          role="alert"
          className="mt-5 flex items-start gap-3 rounded-2xl border border-red-300 bg-red-50 p-4 text-sm text-red-900"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-600" />
          <div>
            <p className="font-semibold">Health check failed</p>
            <p className="mt-0.5 text-red-800">{errorMessage}</p>
          </div>
        </div>
      )}

      {isConnected && (
        <div className="mt-5 space-y-5">
          <div className="flex items-center gap-2.5 rounded-2xl border border-emerald-200 bg-emerald-50/75 px-4 py-3 text-sm text-emerald-950">
            <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-700" />
            <span>
              <strong>{healthData.service}</strong> v{healthData.version} is{" "}
              <span className="font-semibold">{healthData.status}</span> in{" "}
              <code className="rounded bg-surface px-1.5 py-0.5 text-xs">
                {healthData.environment}
              </code>{" "}
              mode.
            </span>
          </div>

          <dl className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {Object.entries(healthData.modules || {}).map(([key, value]) => (
              <div
                key={key}
                className="rounded-2xl border border-border bg-canvas px-4 py-3"
              >
                <dt className="text-xs font-medium text-ink-muted">
                  {MODULE_LABELS[key] || key}
                </dt>
                <dd className="mt-1 font-mono text-sm font-semibold text-ink">
                  {value}
                </dd>
              </div>
            ))}
          </dl>

          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border pt-3 text-xs text-ink-muted">
            <span>Uptime: {healthData.uptime_seconds}s</span>
            <span>
              Last verified:{" "}
              {new Date(healthData.timestamp).toLocaleTimeString()}
            </span>
          </div>
        </div>
      )}
    </section>
  );
}
