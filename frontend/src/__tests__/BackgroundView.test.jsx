import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { BackgroundView } from "../components/background/BackgroundView";

const SAMPLE_VIDEO = {
  video_id: "vid-bg-1",
  original_filename: "biryani_pot.mp4",
  storage_key: "videos/2026/12/vid-bg-1.mp4",
  file_size_bytes: 9867100,
  mime_type: "video/mp4",
};

const SAMPLE_MEDIA = {
  video_id: "vid-bg-1",
  status: "completed",
  metadata: {
    duration_seconds: 68,
    width: 720,
    height: 1280,
    frame_rate: 29.97,
    video_codec: "h264",
    audio_codec: "aac",
  },
  audio: {
    extracted: true,
    format: "wav",
    sample_rate_hz: 16000,
    channels: 1,
    storage_key: "processed/vid-bg-1/audio.wav",
  },
  frame_count: 2,
  frames: [
    {
      index: 1,
      timestamp_seconds: 0,
      width: 720,
      height: 1280,
      storage_key: "processed/vid-bg-1/frames/frame_0001.jpg",
    },
    {
      index: 2,
      timestamp_seconds: 10,
      width: 720,
      height: 1280,
      storage_key: "processed/vid-bg-1/frames/frame_0002.jpg",
    },
  ],
};

const SAMPLE_VISUAL = {
  video_id: "vid-bg-1",
  analysis_id: "ana-bg-1",
  provider: "gemini",
  model_name: "gemini-3.5-flash-lite",
  status: "completed",
  total_frames: 2,
  analyzed_frame_count: 2,
  results: [
    {
      frame_index: 1,
      visible_ingredients: [{ name: "Basmati Rice" }, { name: "Ghee" }],
      cooking_actions: [{ action: "sauteing" }],
      confidence: 0.9,
    },
    {
      frame_index: 2,
      visible_ingredients: [{ name: "Ghee" }, { name: "Saffron" }],
      cooking_actions: [{ action: "simmering" }],
      confidence: 0.8,
    },
  ],
};

describe("BackgroundView", () => {
  it("renders real video properties, frame extraction, processing stats, visual stats, and Previous Page button", () => {
    const onPreviousPage = vi.fn();

    render(
      <BackgroundView
        video={SAMPLE_VIDEO}
        mediaProcessing={SAMPLE_MEDIA}
        visualAnalysis={SAMPLE_VISUAL}
        transcription={{ status: "not_started" }}
        onPreviousPage={onPreviousPage}
      />
    );

    expect(screen.getByText(/1m 08s \(68\.0s\)/)).toBeInTheDocument();
    expect(screen.getByText("720 × 1280 px")).toBeInTheDocument();
    expect(screen.getByText(/HD \(720p\) · Portrait/)).toBeInTheDocument();
    expect(screen.getByText("29.97 fps")).toBeInTheDocument();

    expect(screen.getByText("vid-bg-1")).toBeInTheDocument();
    expect(screen.getByText("videos/2026/12/vid-bg-1.mp4")).toBeInTheDocument();
    expect(screen.getByText("Frame #1")).toBeInTheDocument();
    expect(screen.getByText("Frame #2")).toBeInTheDocument();
    expect(screen.getByText("ana-bg-1")).toBeInTheDocument();
    expect(screen.getByText("gemini · gemini-3.5-flash-lite")).toBeInTheDocument();
    expect(screen.getByText("2 / 2")).toBeInTheDocument();
    expect(screen.getByText("85%")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /previous page/i }));
    expect(onPreviousPage).toHaveBeenCalledTimes(1);
  });

  it("shows honest placeholders without fabricated stats when no video has been processed", () => {
    render(
      <BackgroundView
        video={null}
        mediaProcessing={null}
        visualAnalysis={null}
        transcription={null}
        onPreviousPage={vi.fn()}
      />
    );

    expect(
      screen.getByRole("heading", { name: "No Video Uploaded Yet" })
    ).toBeInTheDocument();
    expect(
      screen.getByText("No extracted frame metadata recorded in this session yet.")
    ).toBeInTheDocument();
  });
});
