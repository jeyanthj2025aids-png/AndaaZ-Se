import { useState } from "react";
import { ArrowRight, Flame, LogOut, Menu, User, X } from "lucide-react";
import { StudioStepIndicator } from "../workspace/StudioStepIndicator";

const STATUS_STYLES = {
  connected: {
    dot: "bg-emerald-400",
    pill: "border-gold/35 bg-forest-surface text-canvas",
    label: "API Connected",
  },
  loading: {
    dot: "bg-gold",
    pill: "border-gold/25 bg-forest-surface text-champagne",
    label: "Checking API",
  },
  error: {
    dot: "bg-red-400",
    pill: "border-red-400/50 bg-red-950/70 text-red-100",
    label: "API Unreachable",
  },
};

export function Header({
  healthState,
  activeView = "landing",
  studioStep = "upload",
  currentUser = null,
  onNavigateLanding,
  onNavigateStudio,
  onNavigateDashboard,
  onNavigateLogin,
  onLogout,
}) {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const style = STATUS_STYLES[healthState] || STATUS_STYLES.loading;

  const handleLandingLink = (event, sectionId) => {
    event.preventDefault();
    setMobileMenuOpen(false);
    onNavigateLanding?.(sectionId);
  };

  const handleStudioLink = (event, targetStep = "upload") => {
    event.preventDefault();
    setMobileMenuOpen(false);
    onNavigateStudio?.(targetStep);
  };

  const handleDashboardLink = (event) => {
    event.preventDefault();
    setMobileMenuOpen(false);
    onNavigateDashboard?.();
  };

  const handleLoginLink = (event) => {
    event.preventDefault();
    setMobileMenuOpen(false);
    if (onNavigateLogin) {
      onNavigateLogin();
    } else {
      window.location.hash = "#/login";
    }
  };

  return (
    <header className="sticky top-0 z-40 border-b border-gold/20 bg-forest text-canvas shadow-editorial">
      <div className="mx-auto flex max-w-7xl items-center justify-between gap-4 px-4 py-3.5 sm:px-6 lg:px-8">
        <a
          href="#/"
          onClick={(e) => handleLandingLink(e)}
          className="atelier-logo group flex shrink-0 items-center gap-3 rounded-xl focus:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-forest"
        >
          <div
            className="atelier-icon flex h-10 w-10 items-center justify-center rounded-xl border border-gold/40 bg-forest-surface text-accent group-hover:border-accent group-hover:bg-accent group-hover:text-surface"
            aria-hidden="true"
          >
            <Flame className="h-5 w-5" strokeWidth={1.9} />
          </div>
          <div>
            <span className="font-serif text-xl font-semibold tracking-tight text-canvas">
              Andaaz Se
            </span>
            <p className="hidden text-[11px] font-medium uppercase tracking-[0.18em] text-gold sm:block">
              Culinary Atelier
            </p>
          </div>
        </a>

        {activeView === "studio" && (
          <div className="hidden lg:block">
            <StudioStepIndicator currentStep={studioStep} />
          </div>
        )}

        <nav
          aria-label="Primary navigation"
          className="hidden shrink-0 items-center gap-5 whitespace-nowrap md:flex xl:gap-7"
        >
          <a
            href="#/dashboard"
            onClick={handleDashboardLink}
            aria-current={activeView === "dashboard" ? "page" : undefined}
            className={`atelier-nav-link text-sm font-medium focus:outline-none focus-visible:text-canvas ${
              activeView === "dashboard"
                ? "text-gold"
                : "text-champagne hover:text-canvas"
            }`}
          >
            Dashboard
          </a>
          <a
            href="#how-it-works"
            onClick={(e) => handleLandingLink(e, "how-it-works")}
            className="atelier-nav-link text-sm font-medium text-champagne hover:text-canvas focus:outline-none focus-visible:text-canvas"
          >
            How It Works
          </a>
          <a
            href="#features"
            onClick={(e) => handleLandingLink(e, "features")}
            className="atelier-nav-link text-sm font-medium text-champagne hover:text-canvas focus:outline-none focus-visible:text-canvas"
          >
            Features
          </a>
          {currentUser ? (
            <div className="flex items-center gap-2.5">
              <span
                title={currentUser.email}
                className="inline-flex items-center gap-1.5 rounded-full border border-gold/30 bg-forest-surface px-3 py-1.5 text-xs font-medium text-canvas"
              >
                <User className="h-3.5 w-3.5 text-gold" aria-hidden="true" />
                <span className="max-w-[130px] truncate">{currentUser.full_name}</span>
              </span>
              <button
                type="button"
                onClick={() => onLogout?.()}
                className="atelier-btn-secondary inline-flex items-center gap-1.5 rounded-full border border-gold/30 bg-forest-surface px-3 py-1.5 text-xs font-semibold text-champagne hover:border-accent hover:text-canvas focus:outline-none focus-visible:ring-2 focus-visible:ring-gold"
              >
                <LogOut className="h-3.5 w-3.5 text-accent" aria-hidden="true" />
                <span>Sign Out</span>
              </button>
            </div>
          ) : (
            <a
              href="#/login"
              onClick={handleLoginLink}
              aria-current={activeView === "login" ? "page" : undefined}
              className={`atelier-nav-link text-sm font-medium focus:outline-none focus-visible:text-canvas ${
                activeView === "login" || activeView === "register"
                  ? "text-gold"
                  : "text-champagne hover:text-canvas"
              }`}
            >
              Sign In
            </a>
          )}

          {activeView === "dev" && (
            <div
              className={`inline-flex items-center gap-2 rounded-full border px-3 py-1 text-xs font-medium ${style.pill}`}
              role="status"
              aria-live="polite"
            >
              <span className={`h-2 w-2 rounded-full ${style.dot}`} />
              <span>{style.label}</span>
            </div>
          )}

          {activeView === "studio" && (
            <a
              href="#/studio/background"
              onClick={(e) => handleStudioLink(e, "background")}
              aria-current={studioStep === "background" ? "page" : undefined}
              className={`rounded-full border px-3.5 py-1.5 text-xs font-semibold transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-gold ${
                studioStep === "background"
                  ? "border-accent bg-accent text-surface"
                  : "border-gold/30 bg-forest-surface text-champagne hover:border-gold hover:text-canvas"
              }`}
            >
              Background
            </a>
          )}

          {activeView === "landing" ? (
            <a
              href="#/studio"
              onClick={handleStudioLink}
              className="atelier-btn-primary group inline-flex items-center gap-2 rounded-full bg-accent px-5 py-2.5 text-sm font-semibold text-surface hover:bg-accent-hover focus:outline-none focus-visible:ring-2 focus-visible:ring-gold focus-visible:ring-offset-2 focus-visible:ring-offset-forest"
            >
              <span>Get Started</span>
              <ArrowRight
                className="atelier-icon h-4 w-4 group-hover:translate-x-0.5"
                aria-hidden="true"
              />
            </a>
          ) : (
            <a
              href="#/"
              onClick={(e) => handleLandingLink(e)}
              className="atelier-btn-secondary inline-flex items-center rounded-full border border-gold/35 bg-forest-surface px-4 py-2 text-xs font-semibold text-canvas hover:border-gold focus:outline-none focus-visible:ring-2 focus-visible:ring-gold"
            >
              Back to Overview
            </a>
          )}
        </nav>

        <div className="flex items-center gap-2.5 md:hidden">
          {activeView === "dev" && (
            <div
              className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium ${style.pill}`}
              role="status"
              aria-live="polite"
            >
              <span className={`h-2 w-2 rounded-full ${style.dot}`} />
              <span>{style.label}</span>
            </div>
          )}

          <button
            type="button"
            onClick={() => setMobileMenuOpen((prev) => !prev)}
            aria-expanded={mobileMenuOpen}
            aria-label={mobileMenuOpen ? "Close navigation menu" : "Open navigation menu"}
            className="atelier-btn-secondary inline-flex h-10 w-10 items-center justify-center rounded-xl border border-gold/30 bg-forest-surface text-canvas focus:outline-none focus-visible:ring-2 focus-visible:ring-accent"
          >
            {mobileMenuOpen ? (
              <X className="h-4 w-4" aria-hidden="true" />
            ) : (
              <Menu className="h-4 w-4" aria-hidden="true" />
            )}
          </button>
        </div>
      </div>

      {activeView === "studio" && (
        <div className="border-t border-gold/15 bg-forest-surface px-4 py-2.5 lg:hidden">
          <div className="mx-auto flex max-w-6xl justify-center sm:justify-start">
            <StudioStepIndicator currentStep={studioStep} />
          </div>
        </div>
      )}

      {mobileMenuOpen && (
        <div className="border-t border-gold/20 bg-forest-surface px-4 py-4 md:hidden">
          <nav
            aria-label="Mobile navigation"
            className="flex flex-col gap-3 text-sm"
          >
            <a
              href="#/dashboard"
              onClick={handleDashboardLink}
              className={`rounded-xl px-3 py-2 font-medium ${
                activeView === "dashboard"
                  ? "bg-accent text-surface"
                  : "text-champagne hover:bg-forest hover:text-canvas"
              }`}
            >
              Dashboard
            </a>
            <a
              href="#how-it-works"
              onClick={(e) => handleLandingLink(e, "how-it-works")}
              className="rounded-xl px-3 py-2 font-medium text-champagne hover:bg-forest hover:text-canvas"
            >
              How It Works
            </a>
            <a
              href="#features"
              onClick={(e) => handleLandingLink(e, "features")}
              className="rounded-xl px-3 py-2 font-medium text-champagne hover:bg-forest hover:text-canvas"
            >
              Features
            </a>
            {currentUser ? (
              <div className="flex flex-col gap-2 border-t border-gold/15 pt-2">
                <div className="flex items-center gap-2 px-3 py-1.5 text-xs text-champagne">
                  <User className="h-3.5 w-3.5 text-gold" aria-hidden="true" />
                  <span className="truncate font-semibold text-canvas">
                    {currentUser.full_name}
                  </span>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    setMobileMenuOpen(false);
                    onLogout?.();
                  }}
                  className="inline-flex items-center gap-2 rounded-xl px-3 py-2 text-left font-medium text-champagne hover:bg-forest hover:text-canvas"
                >
                  <LogOut className="h-4 w-4 text-accent" aria-hidden="true" />
                  <span>Sign Out</span>
                </button>
              </div>
            ) : (
              <a
                href="#/login"
                onClick={handleLoginLink}
                className={`rounded-xl px-3 py-2 font-medium ${
                  activeView === "login" || activeView === "register"
                    ? "bg-accent text-surface"
                    : "text-champagne hover:bg-forest hover:text-canvas"
                }`}
              >
                Sign In
              </a>
            )}
            {activeView === "studio" && (
              <a
                href="#/studio/background"
                onClick={(e) => handleStudioLink(e, "background")}
                className={`rounded-xl px-3 py-2 font-medium ${
                  studioStep === "background"
                    ? "bg-accent text-surface"
                    : "text-champagne hover:bg-forest hover:text-canvas"
                }`}
              >
                Background
              </a>
            )}
            <a
              href="#/studio"
              onClick={(e) => handleStudioLink(e, "upload")}
              className="atelier-btn-primary mt-1 inline-flex items-center justify-center gap-2 rounded-full bg-accent px-5 py-2.5 text-sm font-semibold text-surface hover:bg-accent-hover"
            >
              <span>{activeView === "studio" ? "Studio Workspace" : "Get Started"}</span>
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </a>
          </nav>
        </div>
      )}
    </header>
  );
}
