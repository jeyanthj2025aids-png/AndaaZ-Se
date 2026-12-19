import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { StudioWorkspace } from "../components/workspace/StudioWorkspace";

class MockStudioXHR {
  static instances = [];

  constructor() {
    this.upload = {};
    this.status = 0;
    this.responseText = "";
    MockStudioXHR.instances.push(this);
  }

  open(method, url) {
    this.method = method;
    this.url = url;
  }

  setRequestHeader() {}

  send(body) {
    this.body = body;
  }

  abort() {
    if (this.onabort) {
      this.onabort();
    }
  }

  emitLoad(status, payload) {
    this.status = status;
    this.responseText = JSON.stringify(payload);
    if (this.onload) {
      this.onload();
    }
  }
}

const HEALTHY_DATA = {
  status: "healthy",
  service: "Andaaz Se",
  version: "0.1.0",
  environment: "development",
  timestamp: "2026-12-18T06:00:00Z",
  uptime_seconds: 2.0,
  modules: {
    storage: "local",
    repository: "sqlite",
    ai_provider: "gemini",
    stt_provider: "aws_transcribe",
  },
};

describe("StudioWorkspace three-step workflow and state separation", () => {
  afterEach(() => {
    MockStudioXHR.instances = [];
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it("separates Step 01 Upload, Step 02 Analyse (progress/summary only), and Step 03 Discover (synthesized recipe)", async () => {
    vi.stubGlobal("XMLHttpRequest", MockStudioXHR);

    const completedMediaPayload = {
      video_id: "vid-studio-1",
      status: "completed",
      metadata: {
        duration_seconds: 32,
        width: 1280,
        height: 720,
        has_audio: true,
      },
      audio: {
        extracted: true,
        format: "wav",
      },
      frames: [
        {
          index: 1,
          timestamp_seconds: 0,
          storage_key: "processed/vid-studio-1/frames/frame_0001.jpg",
        },
      ],
      frame_count: 1,
    };

    const completedVisualPayload = {
      video_id: "vid-studio-1",
      analysis_id: "ana-studio-1",
      provider: "gemini",
      model_name: "gemini-3.5-flash-lite",
      status: "completed",
      total_frames: 1,
      analyzed_frame_count: 1,
      results: [
        {
          frame_index: 1,
          frame_storage_key: "processed/vid-studio-1/frames/frame_0001.jpg",
          timestamp_seconds: 0,
          visible_ingredients: [
            {
              name: "ghee",
              estimated_quantity: "2",
              unit: "tbsp",
              uncertainty_label: "approximate",
            },
          ],
          cooking_actions: [
            {
              action: "melting ghee",
              description: "Warming ghee gently in a heavy saucepan.",
              timestamp_seconds: 0,
            },
          ],
          utensils: ["saucepan"],
          cooking_equipment: ["gas stove"],
          cooking_stage: "tempering",
          food_appearance_changes: "Ghee becomes clear and glossy.",
          observations: "Ghee melts cleanly before roasting rice and dal.",
          uncertainty_notes: ["Exact spoon volume is visually estimated."],
          confidence: 0.91,
        },
      ],
    };

    const completedRecipePayload = {
      video_id: "vid-studio-1",
      recipe_id: "rec-studio-1",
      provider: "gemini",
      model_name: "gemini-3.5-flash-lite",
      status: "completed",
      audio_included: false,
      visual_frames_used: 1,
      recipe: {
        dish_title: "Golden Ghee Pongal Base",
        short_description: "Aromatic melted ghee base observed in a saucepan.",
        prep_time: null,
        cook_time: null,
        servings: null,
        ingredients: [
          {
            name: "ghee",
            quantity: "2",
            unit: "tbsp",
            source: "visually_observed",
            certainty: "approximate",
            evidence_timestamps: [0],
          },
        ],
        instructions: [
          {
            step_number: 1,
            title: "Warm ghee",
            instruction: "Melt ghee gently in a heavy saucepan until glossy.",
            timestamp_seconds: 0,
            sources: ["visually_observed"],
            evidence_frame_indices: [1],
            certainty: "approximate",
            uncertainty_note: "Exact spoon volume is visually estimated.",
          },
        ],
        tips_and_uncertainties: ["No spoken audio transcript was available."],
        missing_audio_used: true,
      },
    };

    vi.stubGlobal(
      "fetch",
      vi.fn((url) => {
        const target = String(url);
        if (target.endsWith("/processing")) {
          return Promise.resolve({
            ok: true,
            json: async () => completedMediaPayload,
          });
        }
        if (target.endsWith("/visual-analysis")) {
          return Promise.resolve({
            ok: true,
            json: async () => completedVisualPayload,
          });
        }
        if (target.endsWith("/recipe")) {
          return Promise.resolve({
            ok: true,
            json: async () => completedRecipePayload,
          });
        }
        return Promise.resolve({
          ok: true,
          json: async () => ({ status: "not_started" }),
        });
      })
    );

    const onStepChange = vi.fn();
    const { rerender } = render(
      <StudioWorkspace
        healthData={HEALTHY_DATA}
        studioStep="upload"
        onStepChange={onStepChange}
        onBackToLanding={vi.fn()}
        audioAvailableOverride={false}
      />
    );

    expect(
      screen.queryByText("Backend Service Connection")
    ).not.toBeInTheDocument();

    const visualRadio = screen.getByRole("radio", {
      name: /visual intelligence/i,
    });
    fireEvent.click(visualRadio);

    const input = screen.getByLabelText("Choose cooking video file");
    const file = new File([new Uint8Array(1024)], "pongal_pot.mp4", {
      type: "video/mp4",
    });
    fireEvent.change(input, { target: { files: [file] } });
    fireEvent.click(screen.getByRole("button", { name: /upload video/i }));

    act(() => {
      MockStudioXHR.instances[0].emitLoad(201, {
        video_id: "vid-studio-1",
        original_filename: "pongal_pot.mp4",
        storage_key: "videos/2026/12/vid-studio-1.mp4",
        file_size_bytes: 1024,
        mime_type: "video/mp4",
        uploaded_at: "2026-12-18T06:00:00Z",
        status: "uploaded",
      });
    });

    const continueBtn = screen.getByRole("button", { name: /^continue$/i });
    await waitFor(() => {
      expect(continueBtn).toBeEnabled();
    });

    fireEvent.click(continueBtn);
    expect(onStepChange).toHaveBeenCalledWith("analyse");

    // Step 02: Analyse (concise status & summary only; no raw frame dumps or final recipe)
    rerender(
      <StudioWorkspace
        healthData={HEALTHY_DATA}
        studioStep="analyse"
        onStepChange={onStepChange}
        onBackToLanding={vi.fn()}
        audioAvailableOverride={false}
      />
    );

    await waitFor(() => {
      expect(
        screen.getByRole("heading", {
          level: 2,
          name: /preparing your cooking video/i,
        })
      ).toBeInTheDocument();
    });

    await waitFor(() => {
      expect(
        screen.getByRole("heading", { name: /analyze cooking scenes/i })
      ).toBeInTheDocument();
    });

    expect(
      screen.getByText(
        /Your cooking scenes have been inspected\. Continue to Discover to build your recipe\./i
      )
    ).toBeInTheDocument();

    // Must NOT dump raw observations or render recipe on Analyse
    expect(
      screen.queryByText(/Ghee melts cleanly before roasting/i)
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("heading", { name: /ordered cooking instructions/i })
    ).not.toBeInTheDocument();

    // Audio transcription card stays hidden when audio service is unconfigured
    expect(
      screen.queryByRole("heading", { name: /transcribe spoken instructions/i })
    ).not.toBeInTheDocument();

    const discoverBtn = screen.getByRole("button", {
      name: /discover my recipe/i,
    });
    await waitFor(() => {
      expect(discoverBtn).toBeEnabled();
    });

    fireEvent.click(discoverBtn);
    expect(onStepChange).toHaveBeenCalledWith("discover");

    // Step 03: Discover
    rerender(
      <StudioWorkspace
        healthData={HEALTHY_DATA}
        studioStep="discover"
        onStepChange={onStepChange}
        onBackToLanding={vi.fn()}
        audioAvailableOverride={false}
      />
    );

    await waitFor(() => {
      expect(
        screen.getByRole("heading", { name: "Golden Ghee Pongal Base" })
      ).toBeInTheDocument();
    });

    expect(
      screen.getByRole("heading", { name: /ordered cooking instructions/i })
    ).toBeInTheDocument();
    expect(screen.getByText("Warm ghee")).toBeInTheDocument();
    expect(
      screen.queryByText(/Ghee melts cleanly before roasting/i)
    ).not.toBeInTheDocument();

    // Verify Previous Page from Discover returns cleanly to Step 02 Analyse when started from Studio
    fireEvent.click(screen.getByRole("button", { name: /previous page/i }));
    expect(onStepChange).toHaveBeenCalledWith("analyse");

    // Open dedicated Step 04: Analysis & Evidence page
    fireEvent.click(
      screen.getByRole("button", { name: /analysis & evidence/i })
    );
    expect(onStepChange).toHaveBeenCalledWith("evidence");

    rerender(
      <StudioWorkspace
        healthData={HEALTHY_DATA}
        studioStep="evidence"
        onStepChange={onStepChange}
        onBackToLanding={vi.fn()}
        audioAvailableOverride={false}
      />
    );

    expect(
      screen.getByRole("heading", { level: 2, name: "Analysis & Evidence" })
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Ghee melts cleanly before roasting/i)
    ).toBeInTheDocument();

    // Bottom Previous Page on Step 04 returns to Discover
    fireEvent.click(screen.getByRole("button", { name: /previous page/i }));
    expect(onStepChange).toHaveBeenCalledWith("discover");

    // Optional Background tab exposes technical metadata & statistics cleanly
    rerender(
      <StudioWorkspace
        healthData={HEALTHY_DATA}
        studioStep="background"
        onStepChange={onStepChange}
        onBackToLanding={vi.fn()}
        audioAvailableOverride={false}
      />
    );
    expect(
      screen.getByRole("heading", { level: 1, name: "Background Details." })
    ).toBeInTheDocument();
    expect(screen.getByText("1280 × 720 px")).toBeInTheDocument();
    expect(screen.getByText("vid-studio-1")).toBeInTheDocument();
    expect(screen.getByText(/gemini-3\.5-flash-lite/)).toBeInTheDocument();

    // Return to Discover -> verify selected language & translation cache survive cross-tab navigation
    rerender(
      <StudioWorkspace
        healthData={HEALTHY_DATA}
        studioStep="discover"
        onStepChange={onStepChange}
        onBackToLanding={vi.fn()}
        audioAvailableOverride={false}
      />
    );
    await waitFor(() => {
      expect(
        screen.getByRole("heading", { name: "Golden Ghee Pongal Base" })
      ).toBeInTheDocument();
    });
    expect(screen.getByRole("button", { name: /english/i })).toHaveAttribute(
      "aria-pressed",
      "true"
    );
  });

  it("enables Audio Intelligence and Complete Analysis when backend capabilities report audio available", () => {
    const healthWithAudio = {
      ...HEALTHY_DATA,
      capabilities: {
        audio: { available: true, reason: "Amazon Transcribe active." },
        visual: { available: true, reason: "Gemini Vision active." },
      },
    };

    render(
      <StudioWorkspace
        healthData={healthWithAudio}
        studioStep="upload"
        onStepChange={vi.fn()}
        onBackToLanding={vi.fn()}
      />
    );

    const audioRadio = screen.getByRole("radio", { name: /audio intelligence/i });
    const visualRadio = screen.getByRole("radio", {
      name: /visual intelligence/i,
    });
    const completeRadio = screen.getByRole("radio", {
      name: /complete analysis/i,
    });
    expect(audioRadio).toBeEnabled();
    expect(completeRadio).toBeEnabled();

    fireEvent.click(completeRadio);
    expect(completeRadio).toHaveAttribute("aria-checked", "true");

    fireEvent.keyDown(completeRadio, { key: "ArrowLeft" });
    expect(visualRadio).toHaveAttribute("aria-checked", "true");
  });
});
