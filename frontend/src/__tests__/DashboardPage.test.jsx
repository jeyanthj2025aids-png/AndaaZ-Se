import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { DashboardPage } from "../components/dashboard/DashboardPage";

const SAMPLE_DASHBOARD = {
  summary: {
    total_videos_uploaded: 10,
    total_videos_analyzed: 7,
    total_recipes_generated: 5,
    incomplete_or_failed_count: 5,
    total_translations_cached: 2,
  },
  items: [
    {
      video_id: "vid-hist-1",
      original_filename: "masala_dosa_pan.mp4",
      mime_type: "video/mp4",
      file_size_bytes: 512000,
      uploaded_at: "2026-12-18T10:30:00Z",
      duration_seconds: 52,
      processing_status: "completed",
      visual_analysis_status: "completed",
      transcription_status: "not_started",
      recipe_status: "completed",
      activity_status: "Recipe Generated",
      recipe_id: "rec-hist-1",
      recipe_title: "Crispy Masala Dosa",
      recipe_description: "Golden fermented crepe filled with spiced potato masala.",
      analyzed_frame_count: 6,
      available_languages: ["en", "ta"],
      active_language: "en",
      thumbnail_url: "/api/videos/vid-hist-1/thumbnail",
    },
    {
      video_id: "vid-hist-2",
      original_filename: "broken_clip.mov",
      mime_type: "video/quicktime",
      file_size_bytes: 12000,
      uploaded_at: "2026-12-18T09:15:00Z",
      duration_seconds: null,
      processing_status: "failed",
      visual_analysis_status: "not_started",
      transcription_status: "not_started",
      recipe_status: "not_started",
      activity_status: "Failed",
      recipe_id: null,
      recipe_title: null,
      recipe_description: null,
      analyzed_frame_count: 0,
      available_languages: [],
      active_language: null,
      thumbnail_url: null,
    },
  ],
  pagination: {
    total: 10,
    limit: 8,
    offset: 0,
    has_more: true,
  },
};

describe("DashboardPage", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders summary metrics, activity history, filters, pagination, and reopens historical recipe without re-processing", async () => {
    const fetchMock = vi.fn((url) => {
      const target = String(url);
      if (target.startsWith("/api/dashboard")) {
        return Promise.resolve({ ok: true, json: async () => SAMPLE_DASHBOARD });
      }
      if (target === "/api/videos/vid-hist-1") {
        return Promise.resolve({
          ok: true,
          json: async () => ({
            video_id: "vid-hist-1",
            original_filename: "masala_dosa_pan.mp4",
            storage_key: "videos/2026/12/vid-hist-1.mp4",
            file_size_bytes: 512000,
            mime_type: "video/mp4",
            uploaded_at: "2026-12-18T10:30:00Z",
            status: "media_ready",
          }),
        });
      }
      if (target === "/api/videos/vid-hist-1/processing") {
        return Promise.resolve({
          ok: true,
          json: async () => ({
            video_id: "vid-hist-1",
            status: "completed",
            frame_count: 6,
            metadata: { duration_seconds: 52, width: 1280, height: 720 },
          }),
        });
      }
      if (target === "/api/videos/vid-hist-1/visual-analysis") {
        return Promise.resolve({
          ok: true,
          json: async () => ({
            video_id: "vid-hist-1",
            status: "completed",
            analyzed_frame_count: 6,
            results: [{ frame_index: 1, observations: "Spreading dosa batter." }],
          }),
        });
      }
      if (target === "/api/videos/vid-hist-1/transcription") {
        return Promise.resolve({
          ok: true,
          json: async () => ({ video_id: "vid-hist-1", status: "not_started" }),
        });
      }
      if (target === "/api/preferences") {
        return Promise.resolve({
          ok: true,
          json: async () => ({
            dietary_tags: [],
            excluded_ingredients: [],
            preferred_cuisines: [],
          }),
        });
      }
      if (target.startsWith("/api/recommendations")) {
        return Promise.resolve({
          ok: true,
          json: async () => ({
            scope: "dashboard",
            cached: false,
            based_on_videos_count: 1,
            based_on_recipes_count: 1,
            based_on_ingredients_count: 3,
            recommendations: [
              {
                title: "Crispy Rava Onion Dosa",
                description: "Quick semolina crepe using spices similar to Masala Dosa.",
                category: "recommended_for_you",
                matched_historical_ingredients: ["potato masala", "cumin"],
                suggested_dish_ingredients: ["semolina", "onion", "cumin"],
                matched_search_queries: [],
                reason: "Based on Crispy Masala Dosa in your history.",
                source_video_ids: ["vid-hist-1"],
                source_titles: ["Crispy Masala Dosa"],
                related_recipe_id: "rec-hist-1",
              },
            ],
          }),
        });
      }
      return Promise.reject(new Error(`Unexpected fetch: ${target}`));
    });

    vi.stubGlobal("fetch", fetchMock);
    const onOpenHistoricalSession = vi.fn();
    const onStartNewAnalysis = vi.fn();

    render(
      <DashboardPage
        isActive
        activeSessionVideoId="vid-hist-1"
        activeSessionLanguage="ta"
        onOpenHistoricalSession={onOpenHistoricalSession}
        onStartNewAnalysis={onStartNewAnalysis}
        onPreviousPage={vi.fn()}
      />
    );

    expect(
      screen.getByText(/loading your cooking video history/i)
    ).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getAllByText("Crispy Masala Dosa").length).toBeGreaterThanOrEqual(
        1
      );
    });

    expect(screen.getByText("7")).toBeInTheDocument();
    expect(screen.getAllByText("5").length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText("10 total uploaded")).toBeInTheDocument();
    expect(
      screen.getAllByText("Recipe Generated").length
    ).toBeGreaterThanOrEqual(2);
    expect(screen.getAllByText("Failed").length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText("Tamil")).toBeInTheDocument();
    expect(
      screen.getByAltText("Frame preview from Crispy Masala Dosa")
    ).toHaveAttribute("src", "/api/videos/vid-hist-1/thumbnail");

    // Reopen historical recipe without calling /upload, /process, /analyze-visuals, or /synthesize-recipe
    fireEvent.click(screen.getByRole("button", { name: /open recipe/i }));
    await waitFor(() => {
      expect(onOpenHistoricalSession).toHaveBeenCalledTimes(1);
    });
    expect(onOpenHistoricalSession.mock.calls[0][1]).toBe("discover");
    expect(onOpenHistoricalSession.mock.calls[0][0].preferredLanguage).toBe("ta");

    const calledUrls = fetchMock.mock.calls.map(([u]) => String(u));
    expect(calledUrls.some((u) => u.includes("/process?"))).toBe(false);
    expect(calledUrls.some((u) => u.endsWith("/process"))).toBe(false);
    expect(calledUrls.some((u) => u.includes("/analyze-visuals"))).toBe(false);
    expect(calledUrls.some((u) => u.includes("/synthesize-recipe"))).toBe(false);

    // Search & filter trigger clean dashboard queries
    fireEvent.change(screen.getByLabelText("Search cooking history"), {
      target: { value: "Dosa" },
    });
    fireEvent.click(screen.getByRole("button", { name: /^search$/i }));
    await waitFor(() => {
      expect(
        fetchMock.mock.calls.some(([u]) => String(u).includes("search=Dosa"))
      ).toBe(true);
    });

    // Activity-driven recommendation renders alongside confirmed vs AI-suggested label
    expect(screen.getByText("Crispy Rava Onion Dosa")).toBeInTheDocument();
    expect(screen.getByText("AI-Suggested Dish Ingredients")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /^failed$/i }));
    await waitFor(() => {
      expect(
        fetchMock.mock.calls.some(([u]) => String(u).includes("status=failed"))
      ).toBe(true);
    });

    fireEvent.click(screen.getByRole("button", { name: /start new analysis/i }));
    expect(onStartNewAnalysis).toHaveBeenCalledTimes(1);
  });

  it("handles empty state, API failure retry, and keeps history working even when recommendations fail", async () => {
    let dashboardCalls = 0;
    const fetchMock = vi.fn((url) => {
      const target = String(url);
      if (target.startsWith("/api/dashboard")) {
        dashboardCalls += 1;
        if (dashboardCalls === 1) {
          return Promise.reject(new TypeError("Network down"));
        }
        return Promise.resolve({
          ok: true,
          json: async () => ({
            summary: {
              total_videos_uploaded: 0,
              total_videos_analyzed: 0,
              total_recipes_generated: 0,
              incomplete_or_failed_count: 0,
              total_translations_cached: 0,
            },
            items: [],
            pagination: { total: 0, limit: 8, offset: 0, has_more: false },
          }),
        });
      }
      if (target === "/api/preferences") {
        return Promise.resolve({
          ok: true,
          json: async () => ({
            dietary_tags: [],
            excluded_ingredients: [],
            preferred_cuisines: [],
          }),
        });
      }
      if (target.startsWith("/api/recommendations")) {
        return Promise.resolve({
          ok: false,
          status: 503,
          json: async () => ({
            error: {
              code: "gemini_configuration_error",
              message: "GEMINI_API_KEY is not configured.",
            },
          }),
        });
      }
      return Promise.reject(new Error(`Unexpected fetch: ${target}`));
    });

    vi.stubGlobal("fetch", fetchMock);
    const onStartNewAnalysis = vi.fn();

    render(
      <DashboardPage
        isActive
        onOpenHistoricalSession={vi.fn()}
        onStartNewAnalysis={onStartNewAnalysis}
        onPreviousPage={vi.fn()}
      />
    );

    await waitFor(() => {
      expect(screen.getAllByRole("alert")[0]).toHaveTextContent(
        /unable to reach the backend api/i
      );
    });

    fireEvent.click(screen.getAllByRole("button", { name: /^retry$/i })[0]);

    await waitFor(() => {
      expect(
        screen.getByRole("heading", { name: /no cooking videos analyzed yet/i })
      ).toBeInTheDocument();
    });

    // Recommendation failure never blocked Dashboard empty state or history controls
    expect(
      screen.getByText(/unable to load ai recommendations right now/i)
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /upload first video/i }));
    expect(onStartNewAnalysis).toHaveBeenCalledTimes(1);
  });
});
