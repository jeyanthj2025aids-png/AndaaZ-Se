import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { MediaProcessingCard } from "../components/processing/MediaProcessingCard";

const SAMPLE_VIDEO = {
  video_id: "vid-media-1",
  original_filename: "masala_dosa.mp4",
  storage_key: "videos/2026/12/vid-media-1.mp4",
  file_size_bytes: 204800,
  mime_type: "video/mp4",
  uploaded_at: "2026-12-17T11:30:00Z",
  status: "uploaded",
};

describe("MediaProcessingCard", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("displays user-friendly preparation stages, polls real status, and hides codec/FFprobe jargon", async () => {
    const fetchMock = vi
      .fn()
      // Initial GET /processing -> not_started
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          video_id: "vid-media-1",
          status: "not_started",
          frames: [],
          frame_count: 0,
        }),
      })
      // POST /process -> queued
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          video_id: "vid-media-1",
          status: "queued",
          frames: [],
          frame_count: 0,
        }),
      })
      // Immediate GET /processing -> completed
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          video_id: "vid-media-1",
          status: "completed",
          metadata: {
            duration_seconds: 24.5,
            width: 1280,
            height: 720,
            video_codec: "h264",
            audio_codec: "aac",
            frame_rate: 30,
            has_audio: true,
          },
          audio: {
            extracted: true,
            format: "wav",
            sample_rate_hz: 16000,
            channels: 1,
            storage_key: "processed/vid-media-1/audio.wav",
            reason: null,
          },
          frames: [
            {
              index: 1,
              timestamp_seconds: 0,
              storage_key: "processed/vid-media-1/frames/frame_0001.jpg",
              width: 1280,
              height: 720,
            },
            {
              index: 2,
              timestamp_seconds: 10,
              storage_key: "processed/vid-media-1/frames/frame_0002.jpg",
              width: 1280,
              height: 720,
            },
          ],
          frame_count: 2,
        }),
      });

    vi.stubGlobal("fetch", fetchMock);

    render(<MediaProcessingCard video={SAMPLE_VIDEO} />);

    await waitFor(() => {
      expect(screen.getByText("Ready to prepare")).toBeInTheDocument();
    });

    // Verify understandable 4-stage pipeline labels are shown and technical jargon is absent
    expect(screen.getByText("Preparing video")).toBeInTheDocument();
    expect(screen.getByText("Extracting audio")).toBeInTheDocument();
    expect(screen.getByText("Inspecting cooking scenes")).toBeInTheDocument();
    expect(screen.getByText("Preparing analysis")).toBeInTheDocument();
    expect(screen.queryByText(/ffprobe/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/16 khz mono/i)).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /prepare video/i }));

    await waitFor(() => {
      expect(screen.getByText("Ready for analysis")).toBeInTheDocument();
    });

    expect(screen.getByText("24.5s")).toBeInTheDocument();
    expect(screen.queryByText(/1280 × 720/)).not.toBeInTheDocument();
    expect(screen.queryByText(/h264/i)).not.toBeInTheDocument();
    expect(screen.getByText("Captured for voice review")).toBeInTheDocument();
    expect(screen.queryByText("2 scenes")).not.toBeInTheDocument();
    expect(screen.queryByText("0s · 10s")).not.toBeInTheDocument();
  });

  it("displays unavailable audio reason and failure errors clearly", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          video_id: "vid-media-1",
          status: "failed",
          error_code: "corrupted_video",
          error_message: "Video stream is corrupted and cannot be decoded.",
          audio: {
            extracted: false,
            reason: "Video does not contain an audio stream.",
          },
          frames: [],
          frame_count: 0,
        }),
      });

    vi.stubGlobal("fetch", fetchMock);

    render(<MediaProcessingCard video={SAMPLE_VIDEO} />);

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(
        "Video stream is corrupted and cannot be decoded."
      );
    });
    expect(
      screen.getByText(/Unavailable \(Video does not contain an audio stream\.\)/)
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /retry preparation/i })
    ).toBeInTheDocument();
  });

  it("auto-starts when autoStart is enabled and continues polling across identical active statuses without manual refresh", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const fetchMock = vi
      .fn()
      // Initial GET /processing -> not_started
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          video_id: "vid-media-1",
          status: "not_started",
          frames: [],
          frame_count: 0,
        }),
      })
      // Auto POST /process -> sampling_frames
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          video_id: "vid-media-1",
          status: "sampling_frames",
          frames: [],
          frame_count: 0,
        }),
      })
      // Poll 1 -> still sampling_frames (must keep polling!)
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          video_id: "vid-media-1",
          status: "sampling_frames",
          frames: [],
          frame_count: 0,
        }),
      })
      // Poll 2 -> still sampling_frames
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          video_id: "vid-media-1",
          status: "sampling_frames",
          frames: [],
          frame_count: 0,
        }),
      })
      // Poll 3 -> completed
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          video_id: "vid-media-1",
          status: "completed",
          metadata: { duration_seconds: 15, width: 1280, height: 720, has_audio: false },
          audio: { extracted: false, reason: "No audio stream" },
          frames: [{ index: 1, timestamp_seconds: 0, storage_key: "f1.jpg" }],
          frame_count: 1,
        }),
      });

    vi.stubGlobal("fetch", fetchMock);

    try {
      render(<MediaProcessingCard video={SAMPLE_VIDEO} autoStart />);

      await waitFor(() => {
        expect(fetchMock).toHaveBeenCalledTimes(3);
      });

      await vi.advanceTimersByTimeAsync(2000);

      await waitFor(() => {
        expect(screen.getByText("Ready for analysis")).toBeInTheDocument();
      });
      expect(screen.getByText("15.0s")).toBeInTheDocument();
    } finally {
      vi.useRealTimers();
    }
  });
});
