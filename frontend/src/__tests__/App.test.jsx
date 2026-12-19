import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";

function mockHealthyFetch() {
  return vi.fn((url) => {
    const target = String(url);
    if (target === "/api/auth/me") {
      return Promise.resolve({
        ok: true,
        json: async () => ({
          user_id: "u-test-1",
          full_name: "Test Chef",
          email: "chef@andaaz.test",
          email_verified: true,
          provider: "local",
          created_at: "2026-12-18T05:00:00Z",
        }),
      });
    }
    return Promise.resolve({
      ok: true,
      json: async () => ({
        status: "healthy",
        service: "Andaaz Se",
        version: "0.1.0",
        environment: "development",
        timestamp: "2026-12-18T05:00:00Z",
        uptime_seconds: 1.25,
        modules: {
          storage: "local",
          repository: "sqlite",
          ai_provider: "gemini",
          stt_provider: "aws_transcribe",
        },
        capabilities: {
          audio: {
            available: false,
            reason: "AWS_TRANSCRIBE_S3_BUCKET is not configured.",
          },
          visual: {
            available: true,
            reason: "Gemini vision analysis is configured.",
          },
        },
      }),
    });
  });
}

describe("App navigation, state preservation, and developer diagnostics isolation", () => {
  beforeEach(() => {
    window.location.hash = "";
    vi.spyOn(window, "scrollTo").mockImplementation(() => {});
  });

  afterEach(() => {
    window.location.hash = "";
    vi.restoreAllMocks();
  });

  it("renders the editorial landing page and hides developer diagnostics from customer views", async () => {
    const fetchMock = mockHealthyFetch();
    vi.stubGlobal("fetch", fetchMock);
    render(<App />);

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledTimes(1);
    });

    expect(
      screen.getByRole("heading", {
        name: /every pinch, temper, and simmer/i,
      })
    ).toBeInTheDocument();

    expect(
      screen.queryByText("Backend Service Connection")
    ).not.toBeInTheDocument();
  });

  it("navigates via Get Started, logo, section links, and browser Back/Forward without exposing API diagnostics in Studio", async () => {
    vi.stubGlobal("fetch", mockHealthyFetch());
    render(<App />);

    // Click primary Get Started CTA -> opens Studio
    const getStartedLinks = screen.getAllByRole("link", { name: /get started/i });
    fireEvent.click(getStartedLinks[0]);

    expect(window.location.hash).toBe("#/studio");
    expect(await screen.findByText("Upload a Cooking Video")).toBeVisible();
    expect(
      screen.getAllByText((_, el) => el?.textContent === "01Upload").length
    ).toBeGreaterThanOrEqual(1);
    expect(
      screen.getAllByText((_, el) => el?.textContent === "04Analysis & Evidence").length
    ).toBeGreaterThanOrEqual(1);

    // Developer diagnostics and API badges remain hidden in customer Studio
    expect(screen.queryByText("API Connected")).not.toBeInTheDocument();
    expect(
      screen.queryByText("Backend Service Connection")
    ).not.toBeInTheDocument();
    expect(screen.queryByText("aws_transcribe")).not.toBeInTheDocument();
    expect(screen.queryByText("sqlite")).not.toBeInTheDocument();

    // Select a video file in Studio so state preservation can be verified.
    const fileInput = screen.getByLabelText("Choose cooking video file");
    const sampleVideo = new File([new Uint8Array(512)], "sambar_prep.mp4", {
      type: "video/mp4",
    });
    fireEvent.change(fileInput, { target: { files: [sampleVideo] } });
    expect(screen.getByText("sambar_prep.mp4")).toBeVisible();

    // Click Andaaz Se logo -> returns to Landing Page
    fireEvent.click(screen.getByRole("link", { name: /andaaz se/i }));
    expect(window.location.hash).toBe("#/");
    expect(
      screen.getByRole("heading", { name: /every pinch, temper, and simmer/i })
    ).toBeVisible();

    // Browser Back/Forward simulation via hashchange returns to Studio with file preserved
    act(() => {
      window.location.hash = "#/studio";
      window.dispatchEvent(new HashChangeEvent("hashchange"));
    });
    expect(screen.getByText("Upload a Cooking Video")).toBeVisible();
    expect(screen.getByText("sambar_prep.mp4")).toBeVisible();

    // Direct navigation to analyse hash keeps Step 02 prompt clear without showing raw recipe
    act(() => {
      window.location.hash = "#/studio/analyse";
      window.dispatchEvent(new HashChangeEvent("hashchange"));
    });
    expect(
      screen.getByRole("heading", { name: /upload a cooking video first/i })
    ).toBeVisible();

    // Navigate via Back/Forward to discover and evidence hashes cleanly
    act(() => {
      window.location.hash = "#/studio/discover";
      window.dispatchEvent(new HashChangeEvent("hashchange"));
    });
    expect(
      screen.getByRole("heading", { name: /complete analysis first/i })
    ).toBeVisible();

    act(() => {
      window.location.hash = "#/studio/evidence";
      window.dispatchEvent(new HashChangeEvent("hashchange"));
    });
    expect(
      screen.getByRole("heading", { level: 1, name: "Analysis & Evidence." })
    ).toBeVisible();

    // Optional Background tab is accessible in Studio navigation without leaving Studio state
    const backgroundTab = screen.getByRole("link", { name: "Background" });
    fireEvent.click(backgroundTab);
    expect(window.location.hash).toBe("#/studio/background");
    expect(
      screen.getByRole("heading", { level: 1, name: "Background Details." })
    ).toBeVisible();
    expect(screen.getByText(/sambar_prep\.mp4/i)).toBeInTheDocument();

    // Clicking Dashboard navigates to User Dashboard cleanly without leaving errors
    const dashboardLink = Array.from(
      document.querySelectorAll('nav[aria-label="Primary navigation"] a')
    ).find((el) => el.textContent === "Dashboard");
    fireEvent.click(dashboardLink);
    expect(window.location.hash).toBe("#/dashboard");
    expect(
      screen.getByRole("heading", {
        level: 1,
        name: /welcome back to your culinary studio\./i,
      })
    ).toBeVisible();

    // Clicking How It Works from Dashboard/Studio navigates back to landing section
    const nav = screen.getByRole("navigation", { name: /primary navigation/i });
    const howItWorksLink = Array.from(nav.querySelectorAll("a")).find(
      (el) => el.textContent === "How It Works"
    );
    fireEvent.click(howItWorksLink);
    expect(window.location.hash).toBe("#how-it-works");
    expect(
      screen.getByRole("heading", {
        name: /from raw kitchen footage to structured visual notes/i,
      })
    ).toBeVisible();
  });

  it("renders developer diagnostics only on the #/dev route and supports error recovery", async () => {
    const fetchMock = vi
      .fn()
      .mockRejectedValueOnce(new TypeError("Failed to fetch"))
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          status: "healthy",
          service: "Andaaz Se",
          version: "0.1.0",
          environment: "development",
          timestamp: "2026-12-18T05:01:00Z",
          uptime_seconds: 4.5,
          modules: {
            storage: "local",
            repository: "sqlite",
            ai_provider: "gemini",
            stt_provider: "aws_transcribe",
          },
        }),
      });

    vi.stubGlobal("fetch", fetchMock);
    window.location.hash = "#/dev";
    render(<App />);

    expect(
      screen.getByRole("heading", { name: /system & service health/i })
    ).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByRole("alert")).toBeInTheDocument();
    });
    expect(screen.getAllByText("API Unreachable").length).toBeGreaterThanOrEqual(1);

    fireEvent.click(screen.getByRole("button", { name: /refresh status/i }));

    await waitFor(() => {
      expect(screen.getAllByText("API Connected").length).toBeGreaterThanOrEqual(1);
    });
    expect(screen.getByText("gemini")).toBeVisible();
    expect(screen.getByText("aws_transcribe")).toBeVisible();
    expect(screen.getByText("sqlite")).toBeVisible();
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("preserves Dashboard page, search, filter, and scroll position when opening a recipe and clicking Previous Page", async () => {
    const dashboardPage1 = {
      summary: {
        total_videos_uploaded: 10,
        total_videos_analyzed: 10,
        total_recipes_generated: 10,
        incomplete_or_failed_count: 0,
        total_translations_cached: 0,
      },
      items: [
        {
          video_id: "vid-p1",
          original_filename: "page1_dish.mp4",
          mime_type: "video/mp4",
          file_size_bytes: 1000,
          uploaded_at: "2026-12-18T10:00:00Z",
          duration_seconds: 20,
          processing_status: "completed",
          visual_analysis_status: "completed",
          transcription_status: "not_started",
          recipe_status: "completed",
          activity_status: "Recipe Generated",
          recipe_id: "rec-p1",
          recipe_title: "Page 1 Dish",
          recipe_description: "First page item.",
          analyzed_frame_count: 1,
          available_languages: ["en"],
          active_language: "en",
          thumbnail_url: null,
        },
      ],
      pagination: { total: 10, limit: 8, offset: 0, has_more: true },
    };

    const dashboardPage2 = {
      summary: dashboardPage1.summary,
      items: [
        {
          video_id: "vid-p2",
          original_filename: "paneer_page2.mp4",
          mime_type: "video/mp4",
          file_size_bytes: 2000,
          uploaded_at: "2026-12-18T09:00:00Z",
          duration_seconds: 40,
          processing_status: "completed",
          visual_analysis_status: "completed",
          transcription_status: "not_started",
          recipe_status: "completed",
          activity_status: "Recipe Generated",
          recipe_id: "rec-p2",
          recipe_title: "Palak Paneer Special",
          recipe_description: "Spinach paneer curry from page 2.",
          analyzed_frame_count: 2,
          available_languages: ["en"],
          active_language: "en",
          thumbnail_url: null,
        },
      ],
      pagination: { total: 10, limit: 8, offset: 8, has_more: false },
    };

    const fetchMock = vi.fn((url) => {
      const target = String(url);
      if (target === "/api/health") {
        return Promise.resolve({
          ok: true,
          json: async () => ({
            status: "healthy",
            service: "Andaaz Se",
            version: "0.1.0",
            environment: "development",
            capabilities: {
              audio: { available: false, reason: "Unconfigured" },
              visual: { available: true, reason: "Active" },
            },
          }),
        });
      }
      if (target === "/api/auth/me") {
        return Promise.resolve({
          ok: true,
          json: async () => ({
            user_id: "u-test-1",
            full_name: "Test Chef",
            email: "chef@andaaz.test",
            email_verified: true,
            provider: "local",
            created_at: "2026-12-18T05:00:00Z",
          }),
        });
      }
      if (target.startsWith("/api/dashboard")) {
        const payload = target.includes("offset=8")
          ? dashboardPage2
          : dashboardPage1;
        return Promise.resolve({ ok: true, json: async () => payload });
      }
      if (target === "/api/videos/vid-p2") {
        return Promise.resolve({
          ok: true,
          json: async () => ({
            video_id: "vid-p2",
            original_filename: "paneer_page2.mp4",
            storage_key: "videos/2026/12/vid-p2.mp4",
            file_size_bytes: 2000,
            mime_type: "video/mp4",
            uploaded_at: "2026-12-18T09:00:00Z",
            status: "media_ready",
          }),
        });
      }
      if (target === "/api/videos/vid-p2/processing") {
        return Promise.resolve({
          ok: true,
          json: async () => ({
            video_id: "vid-p2",
            status: "completed",
            frame_count: 2,
            metadata: { duration_seconds: 40, width: 1280, height: 720 },
          }),
        });
      }
      if (target === "/api/videos/vid-p2/visual-analysis") {
        return Promise.resolve({
          ok: true,
          json: async () => ({
            video_id: "vid-p2",
            status: "completed",
            analyzed_frame_count: 2,
            results: [{ frame_index: 1, observations: "Simmering spinach puree." }],
          }),
        });
      }
      if (target === "/api/videos/vid-p2/transcription") {
        return Promise.resolve({
          ok: true,
          json: async () => ({ video_id: "vid-p2", status: "not_started" }),
        });
      }
      if (target === "/api/videos/vid-p2/recipe") {
        return Promise.resolve({
          ok: true,
          json: async () => ({
            video_id: "vid-p2",
            recipe_id: "rec-p2",
            status: "completed",
            recipe: {
              dish_title: "Palak Paneer Special",
              short_description: "Creamy spinach paneer dish.",
              ingredients: [],
              instructions: [
                {
                  step_number: 1,
                  title: "Simmer spinach",
                  instruction: "Simmer puree with paneer cubes.",
                  timestamp_seconds: 0,
                },
              ],
              tips_and_uncertainties: [],
            },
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
      if (
        target.startsWith("/api/recommendations") ||
        target.includes("/recommendations")
      ) {
        return Promise.resolve({
          ok: true,
          json: async () => ({
            scope: "dashboard",
            cached: true,
            based_on_videos_count: 1,
            based_on_recipes_count: 1,
            based_on_ingredients_count: 2,
            recommendations: [],
          }),
        });
      }
      return Promise.reject(new Error(`Unexpected URL: ${target}`));
    });

    vi.stubGlobal("fetch", fetchMock);
    window.location.hash = "#/dashboard";
    Object.defineProperty(window, "scrollY", { value: 340, writable: true });

    render(<App />);

    // Apply status filter, search, and advance to page 2
    await waitFor(() => {
      expect(screen.getAllByText("Page 1 Dish").length).toBeGreaterThanOrEqual(1);
    });

    fireEvent.click(screen.getByRole("button", { name: "Recipe Generated" }));
    fireEvent.change(screen.getByLabelText("Search cooking history"), {
      target: { value: "Palak" },
    });
    fireEvent.click(screen.getByRole("button", { name: /^search$/i }));
    const nextButton = screen.getByRole("button", { name: /^next$/i });
    await waitFor(() => {
      expect(nextButton).toBeEnabled();
    });
    fireEvent.click(nextButton);

    await waitFor(() => {
      expect(
        screen.getAllByText("Palak Paneer Special").length
      ).toBeGreaterThanOrEqual(1);
    });

    // Open Recipe -> navigates to #/studio/discover without re-synthesizing or re-processing
    fireEvent.click(screen.getByRole("button", { name: /open recipe/i }));
    await waitFor(() => {
      expect(window.location.hash).toBe("#/studio/discover");
    });
    await waitFor(() => {
      expect(
        screen.getByRole("heading", { name: "Palak Paneer Special" })
      ).toBeVisible();
    });

    // Clicking Previous Page returns cleanly to #/dashboard with Page 2, filter, search, and scrollY preserved!
    window.scrollTo.mockClear();
    fireEvent.click(screen.getByRole("button", { name: /previous page/i }));

    await waitFor(() => {
      expect(window.location.hash).toBe("#/dashboard");
    });
    expect(screen.getByLabelText("Search cooking history")).toHaveValue("Palak");
    expect(
      screen.getByRole("button", { name: "Recipe Generated" })
    ).toHaveAttribute("aria-pressed", "true");

    await waitFor(() => {
      expect(
        fetchMock.mock.calls.some(
          ([u]) =>
            String(u).includes("offset=8") &&
            String(u).includes("search=Palak") &&
            String(u).includes("status=recipe_generated")
        )
      ).toBe(true);
    });
    await waitFor(() => {
      expect(window.scrollTo).toHaveBeenCalledWith({
        top: 340,
        behavior: "auto",
      });
    });

    const calledUrls = fetchMock.mock.calls.map(([u]) => String(u));
    expect(calledUrls.some((u) => u.includes("/synthesize-recipe"))).toBe(false);
    expect(calledUrls.some((u) => u.includes("/analyze-visuals"))).toBe(false);
  });

  it("gates Studio behind verified login when unauthenticated and returns to Studio after sign in", async () => {
    const fetchMock = vi.fn((url, options) => {
      const target = String(url);
      if (target === "/api/health") {
        return Promise.resolve({
          ok: true,
          json: async () => ({ status: "healthy" }),
        });
      }
      if (target === "/api/auth/me") {
        return Promise.resolve({
          ok: false,
          status: 401,
          json: async () => ({
            error: {
              code: "unauthorized",
              message: "Authentication required. Please sign in.",
            },
          }),
        });
      }
      if (target === "/api/auth/login") {
        expect(options?.credentials).toBe("include");
        return Promise.resolve({
          ok: true,
          json: async () => ({
            user: {
              user_id: "u-login-1",
              full_name: "Meera Nair",
              email: "meera@andaaz.test",
              email_verified: true,
              provider: "local",
              created_at: "2026-12-18T10:00:00Z",
            },
            access_token_expires_in_seconds: 900,
            csrf_token: "csrf-123",
            message: "Signed in successfully.",
          }),
        });
      }
      return Promise.reject(new Error(`Unexpected URL: ${target}`));
    });

    vi.stubGlobal("fetch", fetchMock);
    window.location.hash = "#/studio";
    render(<App />);

    // Unauthenticated users see Login gate rather than broken upload errors
    expect(
      await screen.findByRole("heading", { name: /welcome back/i })
    ).toBeInTheDocument();
    expect(screen.queryByText("Upload a Cooking Video")).not.toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(/email address/i), {
      target: { value: "meera@andaaz.test" },
    });
    fireEvent.change(screen.getByLabelText(/^password$/i), {
      target: { value: "CulinaryChef!2026" },
    });
    fireEvent.click(screen.getByRole("button", { name: /log in/i }));

    expect(await screen.findByText("Upload a Cooking Video")).toBeVisible();
    expect(window.location.hash).toBe("#/studio");
    expect(screen.getByText("Meera Nair")).toBeInTheDocument();
  });
});
