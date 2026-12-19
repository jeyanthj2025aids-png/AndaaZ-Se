export function Footer({ onNavigateLanding, onNavigateStudio }) {
  return (
    <footer className="border-t border-gold/20 bg-forest text-canvas">
      <div className="mx-auto flex max-w-6xl flex-col gap-6 px-4 py-12 sm:flex-row sm:items-center sm:justify-between sm:px-6 lg:px-8">
        <div>
          <span className="font-serif text-xl font-semibold tracking-tight text-canvas">
            Andaaz Se
          </span>
          <p className="mt-1.5 text-sm text-champagne">
            Modern culinary atelier for traditional cooking videos &amp; AI recipe intelligence.
          </p>
        </div>

        <nav
          aria-label="Footer navigation"
          className="flex flex-wrap items-center gap-7 text-sm text-champagne"
        >
          <a
            href="#how-it-works"
            onClick={(e) => {
              e.preventDefault();
              onNavigateLanding("how-it-works");
            }}
            className="atelier-nav-link font-medium hover:text-canvas focus:outline-none"
          >
            How It Works
          </a>
          <a
            href="#features"
            onClick={(e) => {
              e.preventDefault();
              onNavigateLanding("features");
            }}
            className="atelier-nav-link font-medium hover:text-canvas focus:outline-none"
          >
            Features
          </a>
          <a
            href="#/studio"
            onClick={(e) => {
              e.preventDefault();
              onNavigateStudio();
            }}
            className="atelier-btn-secondary rounded-full border border-gold/40 bg-forest-surface px-5 py-2 text-xs font-semibold text-gold hover:border-accent hover:bg-accent hover:text-surface focus:outline-none focus-visible:ring-2 focus-visible:ring-gold"
          >
            Open Studio
          </a>
        </nav>
      </div>
    </footer>
  );
}
