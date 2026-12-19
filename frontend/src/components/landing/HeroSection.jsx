import { ArrowRight, Eye, Sparkles } from "lucide-react";

export function HeroSection({ onNavigateStudio, onNavigateSection }) {
  return (
    <section className="relative isolate overflow-hidden border-b border-gold/20 bg-forest text-canvas">
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 -z-20 bg-cover bg-center bg-no-repeat opacity-35"
        style={{ backgroundImage: "url('/images/tempering-close.jpg')" }}
      />
      <div
        aria-hidden="true"
        className="dark-scrim-hero pointer-events-none absolute inset-0 -z-10"
      />

      <div className="mx-auto grid max-w-6xl grid-cols-1 items-center gap-12 px-4 py-16 sm:px-6 sm:py-22 lg:grid-cols-12 lg:gap-14 lg:px-8 lg:py-24">
        <div className="animate-fade-up lg:col-span-6">
          <p className="inline-flex items-center gap-2 rounded-full border border-gold/40 bg-forest-surface px-4 py-1.5 text-xs font-semibold uppercase tracking-[0.16em] text-gold shadow-sm">
            <Sparkles
              className="atelier-icon h-3.5 w-3.5 text-accent"
              aria-hidden="true"
            />
            <span>Culinary Video Intelligence</span>
          </p>

          <h1 className="mt-6 font-serif text-4xl font-semibold leading-[1.08] tracking-tight text-canvas sm:text-5xl lg:text-[3.45rem]">
            Every pinch, temper, and simmer —{" "}
            <span className="italic text-champagne">observed with care.</span>
          </h1>

          <p className="mt-6 max-w-xl text-base leading-relaxed text-champagne sm:text-lg">
            Andaaz Se examines real cooking videos frame by frame to craft
            authentic structured recipes — distinguishing visible ingredients,
            cookware, and traditional{" "}
            <em className="font-serif italic text-canvas">andaaz</em>{" "}
            quantities with honest certainty.
          </p>

          <div className="mt-9 flex flex-wrap items-center gap-4">
            <a
              href="#/studio"
              onClick={(e) => {
                e.preventDefault();
                onNavigateStudio();
              }}
              className="atelier-btn-primary group inline-flex items-center justify-center gap-2.5 rounded-full bg-accent px-8 py-3.5 text-sm font-semibold text-surface hover:bg-accent-hover focus:outline-none focus-visible:ring-2 focus-visible:ring-gold focus-visible:ring-offset-2 focus-visible:ring-offset-forest"
            >
              <span>Get Started</span>
              <ArrowRight
                className="atelier-icon h-4 w-4 group-hover:translate-x-1"
                aria-hidden="true"
              />
            </a>

            <a
              href="#how-it-works"
              onClick={(e) => {
                e.preventDefault();
                onNavigateSection("how-it-works");
              }}
              className="atelier-btn-secondary inline-flex items-center justify-center rounded-full border border-champagne/35 bg-forest-surface px-6 py-3.5 text-sm font-semibold text-canvas hover:border-gold focus:outline-none focus-visible:ring-2 focus-visible:ring-gold focus-visible:ring-offset-2 focus-visible:ring-offset-forest"
            >
              How It Works
            </a>
          </div>

          <dl className="mt-12 grid grid-cols-2 gap-6 border-t border-gold/20 pt-7 sm:grid-cols-3">
            <div>
              <dt className="text-[11px] font-semibold uppercase tracking-[0.14em] text-gold">
                Scene Preparation
              </dt>
              <dd className="mt-1 font-serif text-lg font-semibold text-canvas">
                Timestamped Keyframes
              </dd>
            </div>
            <div>
              <dt className="text-[11px] font-semibold uppercase tracking-[0.14em] text-gold">
                Culinary AI
              </dt>
              <dd className="mt-1 font-serif text-lg font-semibold text-canvas">
                Vision &amp; Synthesis
              </dd>
            </div>
            <div className="col-span-2 sm:col-span-1">
              <dt className="text-[11px] font-semibold uppercase tracking-[0.14em] text-gold">
                Measurements
              </dt>
              <dd className="mt-1 font-serif text-lg font-semibold text-canvas">
                Uncertainty-Aware
              </dd>
            </div>
          </dl>
        </div>

        <div
          className="animate-fade-up lg:col-span-6"
          style={{ animationDelay: "120ms" }}
        >
          <div className="mx-auto max-w-xl lg:max-w-none">
            <figure className="atelier-card-hover group overflow-hidden rounded-3xl border border-gold/35 bg-forest-surface p-3 shadow-2xl">
              <div className="overflow-hidden rounded-2xl bg-forest">
                <img
                  src="/images/hero-culinary.jpg"
                  alt="Overhead culinary preparation featuring brass cookware, fresh herbs, chopped onions, and whole spices on a warm linen surface"
                  className="atelier-img-zoom aspect-[4/3] w-full object-cover"
                />
              </div>
              <figcaption className="flex flex-wrap items-center justify-between gap-2 px-3.5 py-3 text-xs sm:text-sm">
                <span className="inline-flex items-center gap-2 font-semibold text-canvas">
                  <Eye
                    className="atelier-icon h-4 w-4 text-accent"
                    aria-hidden="true"
                  />
                  Scene-by-scene culinary intelligence
                </span>
                <span className="font-medium text-gold">
                  MP4 &middot; MOV &middot; WebM
                </span>
              </figcaption>
            </figure>
          </div>
        </div>
      </div>
    </section>
  );
}
