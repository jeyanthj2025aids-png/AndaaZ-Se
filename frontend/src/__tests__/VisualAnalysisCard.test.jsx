import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { VisualAnalysisCard } from "../components/vision/VisualAnalysisCard";

const SAMPLE_VIDEO = {
  video_id: "vid-vision-1",
  original_filename: "paneer_tikka.mp4",
  storage_key: "videos/2026/12/vid-vision-1.mp4",
  file_size_bytes: 120000,
  mime_type: "video/mp4",
  uploaded_at: "2026-12-18T09:00:00Z",
  status: "media_ready",
};

const MEDIA_WITH_FRAMES = {
  video_id: "vid-vision-1",
  status: "completed",
  frame_count: 2,
};

describe("VisualAnalysisCard", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("shows progress and concise completion metrics on Analyse without dumping raw frame observations or ingredients", async () => {
    const onStatusChange = vi.fn();
    const fetchMock = vi
      .fn()
      // Initial GET /visual-analysis -> not_started
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          video_id: "vid-vision-1",
          provider: "gemini",
          status: "not_started",
          total_frames: 2,
          analyzed_frame_count: 0,
          results: [],
        }),
      })
      // POST /analyze-visuals -> queued
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          video_id: "vid-vision-1",
          analysis_id: "ana-123",
          provider: "gemini",
          model_name: "gemini-3.5-flash-lite",
          status: "queued",
          total_frames: 2,
          analyzed_frame_count: 0,
          results: [],
        }),
      })
      // Immediate GET /visual-analysis -> completed
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          video_id: "vid-vision-1",
          analysis_id: "ana-123",
          provider: "gemini",
          model_name: "gemini-3.5-flash-lite",
          status: "completed",
          total_frames: 2,
          analyzed_frame_count: 2,
          results: [
            {
              frame_index: 1,
              frame_storage_key: "processed/vid-vision-1/frames/frame_0001.jpg",
              timestamp_seconds: 0,
              visible_ingredients: [
                {
                  name: "paneer cubes",
                  estimated_quantity: "200",
                  unit: "g",
                  uncertainty_label: "approximate",
                },
                {
                  name: "marinade spices",
                  estimated_quantity: null,
                  unit: null,
                  uncertainty_label: "uncertain",
                },
              ],
              cooking_actions: [
                {
                  action: "marinating",
                  description: "Coating paneer cubes in spiced yogurt.",
                  timestamp_seconds: 0,
                },
              ],
              utensils: ["mixing bowl"],
              cooking_equipment: ["prep counter"],
              cooking_stage: "prep",
              food_appearance_changes:
                "Paneer coated evenly in red-orange marinade.",
              observations:
                "Paneer cubes are being tossed in a bowl of marinade.",
              uncertainty_notes: [
                "Spice proportions in marinade are not visible.",
              ],
              confidence: 0.88,
            },
          ],
        }),
      });

    vi.stubGlobal("fetch", fetchMock);

    render(
      <VisualAnalysisCard
        video={SAMPLE_VIDEO}
        mediaProcessing={MEDIA_WITH_FRAMES}
        onStatusChange={onStatusChange}
      />
    );

    await waitFor(() => {
      expect(screen.getByText("Ready for visual analysis")).toBeInTheDocument();
    });

    fireEvent.click(
      screen.getByRole("button", { name: /start visual analysis/i })
    );

    await waitFor(() => {
      expect(screen.getByText("Visual analysis complete")).toBeInTheDocument();
    });

    expect(
      screen.getByText(
        /Your cooking scenes have been inspected\. Continue to Discover to build your recipe\./i
      )
    ).toBeInTheDocument();
    expect(screen.queryByText(/Scenes analyzed:/i)).not.toBeInTheDocument();
    expect(screen.queryByText("2 observed")).not.toBeInTheDocument();
    expect(screen.queryByText("1 captured")).not.toBeInTheDocument();

    // Technical details and raw frame evidence dumps must NOT render in Step 02
    expect(screen.queryByText(/gemini-3\.5-flash-lite/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/ana-123/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Frame #1/i)).not.toBeInTheDocument();
    expect(screen.queryByText("paneer cubes")).not.toBeInTheDocument();
    expect(
      screen.queryByText(/Paneer cubes are being tossed in a bowl/i)
    ).not.toBeInTheDocument();

    expect(onStatusChange).toHaveBeenLastCalledWith(
      expect.objectContaining({ status: "completed", analyzed_frame_count: 2 })
    );
  });

  it("displays clear failure alerts and retry control on visual analysis errors", async () => {
    const fetchMock = vi.fn().mockResolvedValueOnce({
      ok: true,
      json: async () => ({
        video_id: "vid-vision-1",
        provider: "gemini",
        status: "failed",
        total_frames: 2,
        analyzed_frame_count: 0,
        results: [],
        error_code: "gemini_configuration_error",
        error_message: "GEMINI_API_KEY is not configured.",
      }),
    });

    vi.stubGlobal("fetch", fetchMock);

    render(
      <VisualAnalysisCard
        video={SAMPLE_VIDEO}
        mediaProcessing={MEDIA_WITH_FRAMES}
      />
    );

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(
        "GEMINI_API_KEY is not configured."
      );
    });
    expect(
      screen.getByRole("button", { name: /retry visual analysis/i })
    ).toBeInTheDocument();
  });

  it("auto-starts visual analysis and keeps polling when analyzing_frames repeats until completed", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const fetchMock = vi
      .fn()
      // Initial GET -> not_started
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          video_id: "vid-vision-1",
          provider: "gemini",
          status: "not_started",
          total_frames: 2,
          analyzed_frame_count: 0,
          results: [],
        }),
      })
      // Auto POST /analyze-visuals -> analyzing_frames
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          video_id: "vid-vision-1",
          provider: "gemini",
          status: "analyzing_frames",
          total_frames: 2,
          analyzed_frame_count: 0,
          results: [],
        }),
      })
      // Poll 1 -> still analyzing_frames (0/2)
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          video_id: "vid-vision-1",
          provider: "gemini",
          status: "analyzing_frames",
          total_frames: 2,
          analyzed_frame_count: 0,
          results: [],
        }),
      })
      // Poll 2 -> still analyzing_frames (1/2)
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          video_id: "vid-vision-1",
          provider: "gemini",
          status: "analyzing_frames",
          total_frames: 2,
          analyzed_frame_count: 1,
          results: [],
        }),
      })
      // Poll 3 -> completed
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          video_id: "vid-vision-1",
          provider: "gemini",
          status: "completed",
          total_frames: 2,
          analyzed_frame_count: 2,
          results: [
            {
              frame_index: 1,
              timestamp_seconds: 0,
              visible_ingredients: [],
              cooking_actions: [],
              observations: "Hot oil in skillet.",
            },
          ],
        }),
      });

    vi.stubGlobal("fetch", fetchMock);

    try {
      render(
        <VisualAnalysisCard
          video={SAMPLE_VIDEO}
          mediaProcessing={MEDIA_WITH_FRAMES}
          autoStart
        />
      );

      await waitFor(() => {
        expect(screen.getByText("Auto-updating live")).toBeInTheDocument();
      });

      await vi.advanceTimersByTimeAsync(2500);

      await waitFor(() => {
        expect(screen.getByText("Visual analysis complete")).toBeInTheDocument();
      });
    } finally {
      vi.useRealTimers();
    }
  });
});
