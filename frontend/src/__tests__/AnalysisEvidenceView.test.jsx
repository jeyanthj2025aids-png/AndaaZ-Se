import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { AnalysisEvidenceView } from "../components/discover/AnalysisEvidenceView";

const SAMPLE_VIDEO = {
  video_id: "vid-evidence-1",
  original_filename: "paneer_tikka_skillet.mp4",
};

const SAMPLE_MEDIA = {
  video_id: "vid-evidence-1",
  status: "completed",
  metadata: { duration_seconds: 45 },
};

const SAMPLE_VISUAL = {
  video_id: "vid-evidence-1",
  status: "completed",
  results: [
    {
      frame_index: 1,
      timestamp_seconds: 0,
      cooking_stage: "prep",
      observations: "Skillet heats up before paneer is placed.",
      visible_ingredients: [
        {
          name: "paneer cubes",
          estimated_quantity: "200",
          unit: "g",
          uncertainty_label: "approximate",
        },
      ],
      cooking_actions: [
        {
          action: "preheating pan",
          description: "Brushing oil lightly across the skillet.",
          timestamp_seconds: 0,
        },
      ],
      utensils: ["cast-iron skillet"],
      cooking_equipment: ["stovetop"],
      food_appearance_changes: "Light oil sheen forms on pan surface.",
      uncertainty_notes: ["Exact chili powder blend is not identifiable."],
      confidence: 0.9,
    },
  ],
};

describe("AnalysisEvidenceView", () => {
  it("renders dedicated Analysis & Evidence heading, observations, confidence, and Previous Page button", () => {
    const onBackToDiscover = vi.fn();
    const onStartNewVideo = vi.fn();

    render(
      <AnalysisEvidenceView
        video={SAMPLE_VIDEO}
        mediaProcessing={SAMPLE_MEDIA}
        visualAnalysis={SAMPLE_VISUAL}
        transcription={null}
        onBackToDiscover={onBackToDiscover}
        onBackToAnalyse={vi.fn()}
        onStartNewVideo={onStartNewVideo}
      />
    );

    expect(
      screen.getByRole("heading", { name: "Analysis & Evidence" })
    ).toBeInTheDocument();
    expect(screen.getByText(/FRAME 01/)).toBeInTheDocument();
    expect(
      screen.getByText(/Skillet heats up before paneer is placed\./)
    ).toBeInTheDocument();
    expect(screen.getByText(/Confidence: 90%/)).toBeInTheDocument();
    expect(screen.getByText("Contains uncertainty")).toBeInTheDocument();
    expect(screen.getByText("Key Observations")).toBeInTheDocument();
    expect(screen.getByText("Detected Ingredients")).toBeInTheDocument();
    expect(screen.getByText("Cooking Actions")).toBeInTheDocument();
    expect(screen.getByText("Utensils & Equipment")).toBeInTheDocument();
    expect(screen.getByText("cast-iron skillet")).toBeInTheDocument();
    expect(
      screen.getByText(/Exact chili powder blend is not identifiable\./)
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /previous page/i }));
    expect(onBackToDiscover).toHaveBeenCalledTimes(1);

    fireEvent.click(
      screen.getByRole("button", { name: /analyze another video/i })
    );
    expect(onStartNewVideo).toHaveBeenCalledTimes(1);
  });

  it("shows recovery state and Previous Page control when opened without analysis", () => {
    const onBackToDiscover = vi.fn();

    render(
      <AnalysisEvidenceView
        video={SAMPLE_VIDEO}
        mediaProcessing={SAMPLE_MEDIA}
        visualAnalysis={{ status: "not_started", results: [] }}
        transcription={null}
        onBackToDiscover={onBackToDiscover}
        onBackToAnalyse={vi.fn()}
        onStartNewVideo={vi.fn()}
      />
    );

    expect(
      screen.getByRole("heading", { name: /complete analysis first/i })
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /previous page/i }));
    expect(onBackToDiscover).toHaveBeenCalledTimes(1);
  });
});
