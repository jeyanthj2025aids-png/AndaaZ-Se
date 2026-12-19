import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { TranscriptionCard } from "../components/transcription/TranscriptionCard";

const SAMPLE_VIDEO = {
  video_id: "vid-stt-1",
  original_filename: "rasam.mp4",
  storage_key: "videos/2026/12/vid-stt-1.mp4",
  file_size_bytes: 102400,
  mime_type: "video/mp4",
  uploaded_at: "2026-12-17T12:00:00Z",
  status: "media_ready",
};

const MEDIA_WITH_AUDIO = {
  video_id: "vid-stt-1",
  status: "completed",
  audio: {
    extracted: true,
    format: "wav",
    sample_rate_hz: 16000,
    channels: 1,
    storage_key: "processed/vid-stt-1/audio.wav",
  },
};

const MEDIA_WITHOUT_AUDIO = {
  video_id: "vid-stt-1",
  status: "completed",
  audio: {
    extracted: false,
    reason: "Video does not contain an audio stream.",
  },
};

describe("TranscriptionCard", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("starts transcription, polls completion, and displays transcript, timestamps, language, and confidence", async () => {
    const fetchMock = vi
      .fn()
      // Initial GET /transcription -> not_started
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          video_id: "vid-stt-1",
          provider: "aws_transcribe",
          status: "not_started",
          segments: [],
          segment_count: 0,
        }),
      })
      // POST /transcribe -> queued
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          video_id: "vid-stt-1",
          provider: "aws_transcribe",
          status: "queued",
          requested_language_mode: "ta-IN",
          segments: [],
          segment_count: 0,
        }),
      })
      // Immediate GET /transcription -> completed
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          video_id: "vid-stt-1",
          provider: "aws_transcribe",
          job_name: "andaaz-se-vid-stt-1-abc",
          status: "completed",
          requested_language_mode: "ta-IN",
          detected_language: "ta-IN",
          detected_languages: ["ta-IN"],
          average_confidence: 0.935,
          transcript_text: "முதலில் புளி கரைத்துக்கொள்ளவும்.",
          segments: [
            {
              index: 1,
              start_time_seconds: 1.0,
              end_time_seconds: 4.0,
              text: "முதலில் புளி கரைத்துக்கொள்ளவும்.",
              language_code: "ta-IN",
              confidence: 0.935,
            },
          ],
          segment_count: 1,
        }),
      });

    vi.stubGlobal("fetch", fetchMock);

    render(
      <TranscriptionCard
        video={SAMPLE_VIDEO}
        mediaProcessing={MEDIA_WITH_AUDIO}
      />
    );

    await waitFor(() => {
      expect(screen.getByText("Ready to transcribe")).toBeInTheDocument();
    });

    fireEvent.change(screen.getByLabelText("Spoken Language Mode"), {
      target: { value: "ta-IN" },
    });

    fireEvent.click(
      screen.getByRole("button", { name: /start transcription/i })
    );

    await waitFor(() => {
      expect(screen.getByText("Transcript ready")).toBeInTheDocument();
    });

    expect(
      screen.getAllByText("முதலில் புளி கரைத்துக்கொள்ளவும்.").length
    ).toBeGreaterThanOrEqual(1);
    expect(screen.getByText("00:01 – 00:04")).toBeInTheDocument();
    expect(screen.getAllByText("93.5%").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("ta-IN").length).toBeGreaterThanOrEqual(1);
  });

  it("disables transcription when video has no extracted audio", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          video_id: "vid-stt-1",
          provider: "aws_transcribe",
          status: "not_started",
          segments: [],
          segment_count: 0,
        }),
      })
    );

    render(
      <TranscriptionCard
        video={SAMPLE_VIDEO}
        mediaProcessing={MEDIA_WITHOUT_AUDIO}
      />
    );

    await waitFor(() => {
      expect(
        screen.getByText(/Transcription is unavailable because no audio track/i)
      ).toBeInTheDocument();
    });
    expect(
      screen.queryByRole("button", { name: /start transcription/i })
    ).not.toBeInTheDocument();
  });

  it("shows clear AWS configuration failure message when backend returns 503", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          video_id: "vid-stt-1",
          provider: "aws_transcribe",
          status: "not_started",
          segments: [],
          segment_count: 0,
        }),
      })
      .mockResolvedValueOnce({
        ok: false,
        status: 503,
        json: async () => ({
          status: "error",
          error: {
            code: "aws_credentials_missing",
            message: "AWS credentials are missing or incomplete.",
          },
        }),
      });

    vi.stubGlobal("fetch", fetchMock);

    render(
      <TranscriptionCard
        video={SAMPLE_VIDEO}
        mediaProcessing={MEDIA_WITH_AUDIO}
      />
    );

    await waitFor(() => {
      expect(screen.getByText("Ready to transcribe")).toBeInTheDocument();
    });

    fireEvent.click(
      screen.getByRole("button", { name: /start transcription/i })
    );

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(
        "AWS credentials are missing or incomplete."
      );
    });
  });
});
