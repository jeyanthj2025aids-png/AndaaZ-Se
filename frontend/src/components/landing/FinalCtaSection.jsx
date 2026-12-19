import { ArrowRight } from "lucide-react";

export function FinalCtaSection({ onNavigateStudio }) {
  return (
    <section
      aria-labelledby="final-cta-heading"
      className="bg-canvas py-20 sm:py-24"
    >
      <div className="mx-auto max-w-5xl px-4 sm:px-6 lg:px-8">
        <div className="atelier-card-hover relative isolate overflow-hidden rounded-3xl border border-gold/30 bg-forest px-6 py-16 text-center text-canvas shadow-editorial sm:px-12 sm:py-20">
          <div
            aria-hidden="true"
            className="pointer-events-none absolute inset-0 -z-20 bg-cover bg-center bg-no-repeat opacity-35"
            style={{ backgroundImage: "url('/images/feature-tempering.jpg')" }}
          />
          <div
            aria-hidden="true"
            className="dark-scrim-hero pointer-events-none absolute inset-0 -z-10"
          />

          <p className="text-xs font-semibold uppercase tracking-[0.22em] text-gold">
            Enter the Atelier
          </p>
          <h2
            id="final-cta-heading"
            className="mx-auto mt-3 max-w-2xl font-serif text-3xl font-semibold tracking-tight text-canvas sm:text-4xl"
          >
            Open the Studio and analyze your cooking video frame by frame.
          </h2>
          <p className="mx-auto mt-4 max-w-xl text-base leading-relaxed text-champagne">
            Upload a cooking clip, track real scene inspection, and open a
            complete culinary recipe backed by visual evidence.
          </p>

          <div className="mt-9 flex justify-center">
            <a
              href="#/studio"
              onClick={(e) => {
                e.preventDefault();
                onNavigateStudio();
              }}
              className="atelier-btn-primary group inline-flex items-center justify-center gap-2.5 rounded-full bg-accent px-8 py-3.5 text-sm font-semibold text-surface hover:bg-accent-hover focus:outline-none focus-visible:ring-2 focus-visible:ring-gold focus-visible:ring-offset-2 focus-visible:ring-offset-forest"
            >
              <span>Get Started in Studio</span>
              <ArrowRight
                className="atelier-icon h-4 w-4 group-hover:translate-x-1"
                aria-hidden="true"
              />
            </a>
          </div>
        </div>
      </div>
    </section>
  );
}
