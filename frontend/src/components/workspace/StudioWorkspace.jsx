import { useEffect, useState } from "react";
import { ArrowLeft, ArrowRight, Eye, Layers, Mic } from "lucide-react";
import { resolveAnalysisCapabilities } from "../../utils/capabilities";
import { BackgroundView } from "../background/BackgroundView";
import { AnalysisEvidenceView } from "../discover/AnalysisEvidenceView";
import { DiscoverRecipeView } from "../discover/DiscoverRecipeView";
import { MediaProcessingCard } from "../processing/MediaProcessingCard";
import { TranscriptionCard } from "../transcription/TranscriptionCard";
import { VideoUploadCard } from "../upload/VideoUploadCard";
import { VisualAnalysisCard } from "../vision/VisualAnalysisCard";
import { AnalysisModeSelector } from "./AnalysisModeSelector";

const MODE_LABELS = {
  audio: { label: "Audio Intelligence", icon: Mic },
  visual: { label: "Visual Intelligence", icon: Eye },
  complete: { label: "Complete Analysis", icon: Layers },
};

const STEP_BACKDROP = {
  upload: {
    image: "/images/hero-culinary.jpg",
    headerImage: "/images/hero-culinary.jpg",
  },
  analyse: {
    image: "/images/feature-tempering.jpg",
    headerImage: "/images/feature-tempering.jpg",
  },
  discover: {
    image: "/images/feature-prep.jpg",
    headerImage: "/images/tempering-close.jpg",
  },
  evidence: {
    image: "/images/feature-tempering.jpg",
    headerImage: "/images/tempering-close.jpg",
  },
  background: {
    image: "/images/feature-prep.jpg",
    headerImage: "/images/feature-tempering.jpg",
  },
};

const STEP_BANNER = {
  upload: {
    eyebrow: "01 Upload · Culinary Studio",
    heading: "Let's discover what's cooking.",
    description:
      "Upload a cooking video and let Andaaz Se understand the recipe behind it.",
  },
  analyse: {
    eyebrow: "02 Analyse · Processing & Intelligence",
    heading: "Analyzing your cooking video.",
    description:
      "Track real preparation and cooking scene analysis progress before discovering your recipe.",
  },
  discover: {
    eyebrow: "03 Discover · Synthesized Recipe",
    heading: "Your discovered cooking recipe.",
    description:
      "Structured recipe synthesized from observed cooking scenes, ingredients, and timestamps.",
  },
  evidence: {
    eyebrow: "04 Analysis & Evidence · Source Observations",
    heading: "Analysis & Evidence.",
    description:
      "Inspect the spoken transcript and timestamped cooking frames that support your synthesized recipe.",
  },
  background: {
    eyebrow: "Optional Telemetry · Technical Background",
    heading: "Background Details.",
    description:
      "Technical video metadata, frame extraction details, and real processing statistics for this session.",
  },
};

export function StudioWorkspace({
  healthData,
  studioStep = "upload",
  onStepChange,
  onBackToLanding,
  onReturnToOrigin,
  onClearOrigin,
  entryOrigin = null,
  audioAvailableOverride = null,
  historicalSession = null,
  resetSessionKey = 0,
  onSessionStateChange,
  onOpenReferenceVideo,
}) {
  const [uploadedVideo, setUploadedVideo] = useState(null);
  const [mediaProcessing, setMediaProcessing] = useState(null);
  const [visualAnalysis, setVisualAnalysis] = useState(null);
  const [transcription, setTranscription] = useState(null);
  const [selectedMode, setSelectedMode] = useState(null);
  const [selectedLanguage, setSelectedLanguage] = useState("en");
  const [recipeTranslations, setRecipeTranslations] = useState({});
  const [lastCustomerStep, setLastCustomerStep] = useState("upload");

  useEffect(() => {
    if (!historicalSession) {
      return;
    }
    setUploadedVideo(historicalSession.video || null);
    setMediaProcessing(historicalSession.mediaProcessing || null);
    setVisualAnalysis(historicalSession.visualAnalysis || null);
    setTranscription(historicalSession.transcription || null);
    setSelectedMode(historicalSession.selectedMode || "visual");
    setSelectedLanguage(historicalSession.preferredLanguage || "en");
    setRecipeTranslations({});
  }, [historicalSession]);

  useEffect(() => {
    if (resetSessionKey <= 0) {
      return;
    }
    setUploadedVideo(null);
    setMediaProcessing(null);
    setVisualAnalysis(null);
    setTranscription(null);
    setSelectedMode(null);
    setSelectedLanguage("en");
    setRecipeTranslations({});
  }, [resetSessionKey]);

  useEffect(() => {
    onSessionStateChange?.({
      videoId: uploadedVideo?.video_id || null,
      language: selectedLanguage,
    });
  }, [uploadedVideo?.video_id, selectedLanguage, onSessionStateChange]);

  const capabilities = resolveAnalysisCapabilities(
    healthData,
    audioAvailableOverride
  );

  const selectedModeIsValid =
    Boolean(selectedMode) && Boolean(capabilities[selectedMode]?.available);
  const canContinueToAnalyse = Boolean(uploadedVideo) && selectedModeIsValid;

  const effectiveStep =
    studioStep === "background"
      ? "background"
      : studioStep === "evidence"
        ? "evidence"
        : studioStep === "discover"
          ? "discover"
          : studioStep === "analyse"
            ? "analyse"
            : "upload";

  useEffect(() => {
    if (effectiveStep !== "background") {
      setLastCustomerStep(effectiveStep);
    }
  }, [effectiveStep]);

  const mediaReady = mediaProcessing?.status === "completed";

  const visualRequired =
    selectedMode === "visual" || selectedMode === "complete";
  const audioRequired =
    capabilities.audio.available &&
    (selectedMode === "audio" || selectedMode === "complete") &&
    Boolean(mediaProcessing?.audio?.extracted);

  const visualDone = visualAnalysis?.status === "completed";
  const audioDone = transcription?.status === "completed";

  const canContinueToDiscover =
    Boolean(uploadedVideo) &&
    selectedModeIsValid &&
    mediaReady &&
    (!visualRequired || visualDone) &&
    (!audioRequired || audioDone);

  const activeModeMeta = MODE_LABELS[selectedMode] || MODE_LABELS.visual;
  const ActiveModeIcon = activeModeMeta.icon;
  const banner = STEP_BANNER[effectiveStep] || STEP_BANNER.upload;
  const backdrop = STEP_BACKDROP[effectiveStep] || STEP_BACKDROP.upload;
  const isAnalyseBackdrop = effectiveStep === "analyse";

  return (
    <div
      className={`relative isolate min-h-[calc(100vh-4.5rem)] transition-colors duration-500 ${
        isAnalyseBackdrop ? "bg-forest text-canvas" : "bg-canvas text-ink"
      }`}
    >
      {/* Culinary backdrop over subtle kitchen photography (Deep Forest pan backdrop for Analyse, Warm Ivory for Upload & Discover) */}
      <div
        aria-hidden="true"
        className={`pointer-events-none fixed inset-0 -z-20 bg-cover bg-center bg-no-repeat transition-all duration-700 ${
          isAnalyseBackdrop ? "opacity-[0.42]" : "opacity-[0.26]"
        }`}
        style={{ backgroundImage: `url('${backdrop.image}')` }}
      />
      <div
        aria-hidden="true"
        className={`pointer-events-none fixed inset-0 -z-10 ${
          isAnalyseBackdrop ? "dark-scrim-hero" : "ivory-scrim-studio"
        }`}
      />

      <main className="mx-auto max-w-5xl px-4 py-8 sm:px-6 sm:py-10">
        {/* Signature Deep Forest Atelier Top Banner */}
        <section className="relative isolate overflow-hidden rounded-3xl border border-gold/30 bg-forest px-6 py-7 text-canvas shadow-editorial transition-all duration-500 sm:px-8 sm:py-8">
          <div
            aria-hidden="true"
            className="pointer-events-none absolute inset-0 -z-20 bg-cover bg-center bg-no-repeat opacity-25 transition-all duration-700"
            style={{ backgroundImage: `url('${backdrop.headerImage}')` }}
          />
          <div
            aria-hidden="true"
            className="dark-scrim-hero pointer-events-none absolute inset-0 -z-10"
          />

          <div className="flex flex-wrap items-start justify-between gap-4">
            <div key={effectiveStep} className="animate-fade-up">
              <p className="inline-flex items-center gap-2 rounded-full border border-gold/40 bg-forest-surface px-3.5 py-1 text-xs font-semibold uppercase tracking-[0.16em] text-gold">
                <span>{banner.eyebrow}</span>
              </p>
              <h1 className="mt-3.5 font-serif text-3xl font-semibold tracking-tight text-canvas sm:text-4xl">
                {banner.heading}
              </h1>
              <p className="mt-2 max-w-2xl text-base leading-relaxed text-champagne">
                {banner.description}
              </p>
            </div>

            <a
              href="#/"
              onClick={(e) => {
                e.preventDefault();
                onBackToLanding?.();
              }}
              className="atelier-btn-secondary group inline-flex items-center gap-2 rounded-full border border-gold/35 bg-forest-surface px-4 py-2 text-xs font-semibold text-canvas hover:border-gold focus:outline-none focus-visible:ring-2 focus-visible:ring-gold"
            >
              <ArrowLeft
                className="atelier-icon h-3.5 w-3.5 text-accent group-hover:-translate-x-0.5"
                aria-hidden="true"
              />
              <span>Overview</span>
            </a>
          </div>
        </section>

        {/* Step 01: Upload & Analysis Selection (kept mounted to preserve preview & selection state) */}
        <div
          hidden={effectiveStep !== "upload"}
          aria-hidden={effectiveStep !== "upload"}
          className={
            effectiveStep === "upload"
              ? "mt-7 space-y-6 animate-page-enter"
              : "hidden"
          }
        >
          <VideoUploadCard
            onUploadSuccess={(video) => {
              setUploadedVideo(video);
              setMediaProcessing(null);
              setVisualAnalysis(null);
              setTranscription(null);
              setSelectedLanguage("en");
              setRecipeTranslations({});
              onClearOrigin?.();
            }}
            onResetUpload={() => {
              setUploadedVideo(null);
              setMediaProcessing(null);
              setVisualAnalysis(null);
              setTranscription(null);
              setSelectedLanguage("en");
              setRecipeTranslations({});
              onClearOrigin?.();
              onStepChange?.("upload");
            }}
          />

          <AnalysisModeSelector
            selectedMode={selectedMode}
            onSelectMode={(mode) => setSelectedMode(mode)}
            capabilities={capabilities}
          />

          {/* Bottom Continue Bar: high-contrast Deep Forest when ready, clean Soft Cream when waiting */}
          <div
            className={`flex flex-col items-stretch justify-between gap-4 rounded-2xl border px-6 py-4 transition-all duration-300 sm:flex-row sm:items-center ${
              canContinueToAnalyse
                ? "border-accent bg-forest text-canvas shadow-copper-selected"
                : "border-border bg-surface text-ink shadow-editorial"
            }`}
          >
            <div className="flex items-center gap-3 text-sm sm:text-[15px]">
              <span
                aria-hidden="true"
                className={`h-2.5 w-2.5 shrink-0 rounded-full transition-colors duration-300 ${
                  canContinueToAnalyse
                    ? "animate-copper-breathe bg-accent"
                    : "bg-champagne"
                }`}
              />
              {!uploadedVideo ? (
                <span className="text-ink-muted">
                  Upload a valid cooking video to continue to analysis.
                </span>
              ) : !selectedModeIsValid ? (
                <span className="text-ink-muted">
                  Select an available analysis mode above to continue.
                </span>
              ) : (
                <span className="text-champagne">
                  Ready to analyse{" "}
                  <strong className="text-canvas">
                    {uploadedVideo.original_filename}
                  </strong>{" "}
                  with{" "}
                  <strong className="text-gold">{activeModeMeta.label}</strong>.
                </span>
              )}
            </div>

            <div className="flex flex-wrap items-center justify-end gap-3">
              <button
                type="button"
                onClick={() => onBackToLanding?.()}
                className={`atelier-btn-secondary group inline-flex items-center justify-center gap-2 rounded-full border px-5 py-2.5 text-sm font-semibold focus:outline-none focus-visible:ring-2 focus-visible:ring-gold ${
                  canContinueToAnalyse
                    ? "border-gold/35 bg-forest-surface text-canvas hover:border-gold"
                    : "border-border bg-canvas text-ink hover:border-accent"
                }`}
              >
                <ArrowLeft
                  className="atelier-icon h-4 w-4 text-accent group-hover:-translate-x-0.5"
                  aria-hidden="true"
                />
                <span>Previous Page</span>
              </button>

              <button
                type="button"
                disabled={!canContinueToAnalyse}
                onClick={() => onStepChange?.("analyse")}
                className={`atelier-btn-primary group inline-flex shrink-0 items-center justify-center gap-2 rounded-full px-7 py-3 text-sm font-semibold shadow-sm focus:outline-none focus-visible:ring-2 focus-visible:ring-gold disabled:translate-y-0 disabled:cursor-not-allowed disabled:shadow-none ${
                  canContinueToAnalyse
                    ? "bg-accent text-surface hover:bg-accent-hover"
                    : "border border-border bg-surface-muted text-ink-muted"
                }`}
              >
                <span>Continue</span>
                <ArrowRight
                  className="atelier-icon h-4 w-4 group-hover:translate-x-1"
                  aria-hidden="true"
                />
              </button>
            </div>
          </div>
        </div>

        {/* Step 02: Analyse Page */}
        {canContinueToAnalyse ? (
          <div
            hidden={effectiveStep !== "analyse"}
            aria-hidden={effectiveStep !== "analyse"}
            className={
              effectiveStep === "analyse"
                ? "mt-7 space-y-6 animate-page-enter"
                : "hidden"
            }
          >
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-gold/30 bg-forest px-5 py-3.5 text-canvas shadow-editorial">
              <div className="flex flex-wrap items-center gap-3 text-sm">
                <span className="font-serif text-base font-semibold text-canvas">
                  {uploadedVideo.original_filename}
                </span>
                <span className="inline-flex items-center gap-1.5 rounded-full border border-accent/60 bg-forest-surface px-3.5 py-1 text-xs font-semibold text-gold">
                  <ActiveModeIcon
                    className="h-3.5 w-3.5 text-accent"
                    aria-hidden="true"
                  />
                  <span>{activeModeMeta.label}</span>
                </span>
              </div>

              <button
                type="button"
                onClick={() => onStepChange?.("upload")}
                className="atelier-btn-secondary group inline-flex items-center gap-1.5 rounded-full border border-gold/30 bg-forest-surface px-4 py-1.5 text-xs font-semibold text-canvas hover:border-gold focus:outline-none focus-visible:ring-2 focus-visible:ring-gold"
              >
                <ArrowLeft
                  className="atelier-icon h-3.5 w-3.5 text-accent group-hover:-translate-x-0.5"
                  aria-hidden="true"
                />
                <span>Change video or mode</span>
              </button>
            </div>

            <MediaProcessingCard
              key={uploadedVideo.video_id}
              video={uploadedVideo}
              autoStart={effectiveStep === "analyse"}
              onStatusChange={(next) => setMediaProcessing(next)}
            />

            {mediaReady && (
              <>
                {capabilities.audio.available &&
                  (selectedMode === "audio" || selectedMode === "complete") && (
                    <TranscriptionCard
                      key={`stt-${uploadedVideo.video_id}`}
                      video={uploadedVideo}
                      mediaProcessing={mediaProcessing}
                      onStatusChange={(next) => setTranscription(next)}
                    />
                  )}

                {(selectedMode === "visual" || selectedMode === "complete") && (
                  <VisualAnalysisCard
                    key={`vision-${uploadedVideo.video_id}`}
                    video={uploadedVideo}
                    mediaProcessing={mediaProcessing}
                    autoStart={effectiveStep === "analyse"}
                    onStatusChange={(next) => setVisualAnalysis(next)}
                  />
                )}
              </>
            )}

            {/* Step 02 -> Step 03 Discover Footer Bar */}
            <div
              className={`flex flex-col items-stretch justify-between gap-4 rounded-2xl border px-6 py-4 transition-all duration-300 sm:flex-row sm:items-center ${
                canContinueToDiscover
                  ? "border-accent bg-forest text-canvas shadow-copper-selected"
                  : "border-border bg-surface text-ink shadow-editorial"
              }`}
            >
              <div className="flex items-center gap-3 text-sm sm:text-[15px]">
                <span
                  aria-hidden="true"
                  className={`h-2.5 w-2.5 shrink-0 rounded-full transition-colors duration-300 ${
                    canContinueToDiscover
                      ? "animate-copper-breathe bg-emerald-400"
                      : "bg-champagne"
                  }`}
                />
                {canContinueToDiscover ? (
                  <span className="text-champagne">
                    Analysis is complete. Ready to synthesize and inspect your
                    full recipe in{" "}
                    <strong className="text-gold">Discover</strong>.
                  </span>
                ) : (
                  <span className="text-ink-muted">
                    Complete video preparation and scene analysis above to
                    unlock your recipe.
                  </span>
                )}
              </div>

              <div className="flex flex-wrap items-center justify-end gap-3">
                <button
                  type="button"
                  onClick={() => {
                    if (
                      entryOrigin?.view === "dashboard" &&
                      entryOrigin?.entryStep === "analyse" &&
                      onReturnToOrigin
                    ) {
                      onReturnToOrigin();
                      return;
                    }
                    onStepChange?.("upload");
                  }}
                  className={`atelier-btn-secondary group inline-flex items-center justify-center gap-2 rounded-full border px-5 py-2.5 text-sm font-semibold focus:outline-none focus-visible:ring-2 focus-visible:ring-gold ${
                    canContinueToDiscover
                      ? "border-gold/35 bg-forest-surface text-canvas hover:border-gold"
                      : "border-border bg-canvas text-ink hover:border-accent"
                  }`}
                >
                  <ArrowLeft
                    className="atelier-icon h-4 w-4 text-accent group-hover:-translate-x-0.5"
                    aria-hidden="true"
                  />
                  <span>Previous Page</span>
                </button>

                <button
                  type="button"
                  disabled={!canContinueToDiscover}
                  onClick={() => onStepChange?.("discover")}
                  className={`atelier-btn-primary group inline-flex shrink-0 items-center justify-center gap-2 rounded-full px-7 py-3 text-sm font-semibold shadow-sm focus:outline-none focus-visible:ring-2 focus-visible:ring-gold disabled:translate-y-0 disabled:cursor-not-allowed disabled:shadow-none ${
                    canContinueToDiscover
                      ? "bg-accent text-surface hover:bg-accent-hover"
                      : "border border-border bg-surface-muted text-ink-muted"
                  }`}
                >
                  <span>Discover My Recipe</span>
                  <ArrowRight
                    className="atelier-icon h-4 w-4 group-hover:translate-x-1"
                    aria-hidden="true"
                  />
                </button>
              </div>
            </div>
          </div>
        ) : (
          effectiveStep === "analyse" && (
            <div className="mt-7 animate-page-enter space-y-6">
              <section
                aria-labelledby="analyse-empty-heading"
                className="rounded-3xl border border-border bg-surface p-8 text-center text-ink shadow-editorial"
              >
                <p className="text-xs font-semibold uppercase tracking-[0.2em] text-accent-dark">
                  Step 02 · Analyse
                </p>
                <h2
                  id="analyse-empty-heading"
                  className="mt-2 font-serif text-2xl font-semibold text-ink"
                >
                  Upload a Cooking Video First
                </h2>
                <p className="mx-auto mt-2 max-w-md text-sm leading-relaxed text-ink-muted">
                  No video is loaded in this browser session yet. Return to Step
                  01 to upload your video and choose an analysis mode.
                </p>
                <div className="mt-6">
                  <button
                    type="button"
                    onClick={() => onStepChange?.("upload")}
                    className="atelier-btn-primary inline-flex items-center gap-2 rounded-full bg-accent px-6 py-2.5 text-sm font-semibold text-surface hover:bg-accent-hover"
                  >
                    <ArrowLeft className="h-4 w-4" aria-hidden="true" />
                    <span>Go to Upload</span>
                  </button>
                </div>
              </section>

              <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-border bg-surface px-6 py-4 text-ink shadow-editorial">
                <button
                  type="button"
                  onClick={() => onStepChange?.("upload")}
                  className="atelier-btn-secondary group inline-flex items-center gap-2 rounded-full border border-border bg-canvas px-5 py-2.5 text-sm font-semibold text-ink hover:border-accent"
                >
                  <ArrowLeft
                    className="atelier-icon h-4 w-4 text-accent-dark group-hover:-translate-x-0.5"
                    aria-hidden="true"
                  />
                  <span>Previous Page</span>
                </button>
              </div>
            </div>
          )
        )}

        {/* Step 03: Discover Page */}
        {effectiveStep === "discover" && (
          <DiscoverRecipeView
            key={`discover-${uploadedVideo?.video_id || "none"}`}
            video={uploadedVideo}
            selectedMode={selectedMode}
            mediaProcessing={mediaProcessing}
            visualAnalysis={visualAnalysis}
            transcription={transcription}
            selectedLanguage={selectedLanguage}
            onLanguageChange={setSelectedLanguage}
            recipeTranslations={recipeTranslations}
            onCacheTranslation={(recipeId, langCode, translatedPayload) => {
              setRecipeTranslations((prev) => ({
                ...prev,
                [recipeId]: {
                  ...(prev[recipeId] || {}),
                  [langCode]: translatedPayload,
                },
              }));
            }}
            onBackToAnalyse={() => onStepChange?.("analyse")}
            onPreviousPage={() => {
              if (entryOrigin?.view === "dashboard" && onReturnToOrigin) {
                onReturnToOrigin();
                return;
              }
              onStepChange?.("analyse");
            }}
            onOpenEvidence={() => onStepChange?.("evidence")}
            onOpenReferenceVideo={onOpenReferenceVideo}
            onStartNewVideo={() => {
              onClearOrigin?.();
              onStepChange?.("upload");
            }}
          />
        )}

        {/* Step 04: Separate Analysis & Evidence Page */}
        {effectiveStep === "evidence" && (
          <AnalysisEvidenceView
            key={`evidence-${uploadedVideo?.video_id || "none"}`}
            video={uploadedVideo}
            mediaProcessing={mediaProcessing}
            visualAnalysis={visualAnalysis}
            transcription={transcription}
            onBackToDiscover={() => {
              if (
                entryOrigin?.view === "dashboard" &&
                entryOrigin?.entryStep === "evidence" &&
                onReturnToOrigin
              ) {
                onReturnToOrigin();
                return;
              }
              onStepChange?.("discover");
            }}
            onBackToAnalyse={() => onStepChange?.("analyse")}
            onStartNewVideo={() => {
              onClearOrigin?.();
              onStepChange?.("upload");
            }}
          />
        )}

        {/* Optional Background Tab */}
        {effectiveStep === "background" && (
          <BackgroundView
            video={uploadedVideo}
            mediaProcessing={mediaProcessing}
            visualAnalysis={visualAnalysis}
            transcription={transcription}
            onPreviousPage={() => onStepChange?.(lastCustomerStep)}
          />
        )}
      </main>
    </div>
  );
}
