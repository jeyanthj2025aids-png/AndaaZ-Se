import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { DiscoverRecipeView } from "../components/discover/DiscoverRecipeView";

const SAMPLE_VIDEO = {
  video_id: "vid-discover-1",
  original_filename: "paneer_tikka_skillet.mp4",
};

const SAMPLE_MEDIA = {
  video_id: "vid-discover-1",
  status: "completed",
  metadata: {
    duration_seconds: 45,
    width: 1280,
    height: 720,
  },
};

const SAMPLE_VISUAL = {
  video_id: "vid-discover-1",
  status: "completed",
  analyzed_frame_count: 2,
  results: [
    {
      frame_index: 1,
      frame_storage_key: "f1.jpg",
      timestamp_seconds: 0,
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
      cooking_stage: "prep",
      food_appearance_changes: "Light oil sheen forms on pan surface.",
      observations: "Skillet heats up before paneer is placed.",
      uncertainty_notes: [],
      confidence: 0.9,
    },
    {
      frame_index: 2,
      frame_storage_key: "f2.jpg",
      timestamp_seconds: 10,
      visible_ingredients: [
        {
          name: "spice paste",
          estimated_quantity: null,
          unit: null,
          uncertainty_label: "uncertain",
        },
      ],
      cooking_actions: [
        {
          action: "pan searing",
          description: "Searing marinated paneer cubes in a hot cast-iron pan.",
          timestamp_seconds: 10,
        },
      ],
      utensils: ["cast-iron skillet", "tongs"],
      cooking_equipment: ["stovetop"],
      cooking_stage: "searing",
      food_appearance_changes: "Edges turn golden brown.",
      observations: "Paneer cubes are sizzling on medium-high heat.",
      uncertainty_notes: ["Exact chili powder blend is not identifiable."],
      confidence: 0.85,
    },
  ],
};

const SYNTHESIZED_RECIPE_PAYLOAD = {
  video_id: "vid-discover-1",
  recipe_id: "rec-1",
  provider: "gemini",
  model_name: "gemini-3.5-flash-lite",
  status: "completed",
  audio_included: false,
  visual_frames_used: 2,
  recipe: {
    dish_title: "Pan-Seared Paneer Tikka",
    short_description:
      "Golden pan-seared paneer cubes cooked over a cast-iron skillet.",
    prep_time: null,
    cook_time: null,
    servings: null,
    ingredients: [
      {
        name: "paneer cubes",
        quantity: "200",
        unit: "g",
        preparation_note: "cubed",
        source: "visually_observed",
        certainty: "approximate",
        evidence_timestamps: [0],
        notes: "Visually estimated weight.",
      },
      {
        name: "oil",
        quantity: null,
        unit: null,
        preparation_note: null,
        source: "inferred",
        certainty: "uncertain",
        evidence_timestamps: [0],
        notes: "Quantity unclear.",
      },
    ],
    instructions: [
      {
        step_number: 1,
        title: "Preheat skillet",
        instruction: "Warm a light film of oil in a cast-iron skillet.",
        timestamp_seconds: 0,
        duration_note: null,
        sources: ["visually_observed"],
        evidence_frame_indices: [1],
        certainty: "certain",
        uncertainty_note: null,
      },
      {
        step_number: 2,
        title: "Sear paneer cubes",
        instruction: "Place paneer on the hot pan and sear until edges turn golden.",
        timestamp_seconds: 10,
        duration_note: null,
        sources: ["visually_observed"],
        evidence_frame_indices: [2],
        certainty: "approximate",
        uncertainty_note: "Spice marinade composition is unconfirmed.",
      },
    ],
    tips_and_uncertainties: [
      "Spoken audio was unavailable, so marinade proportions could not be confirmed.",
    ],
    missing_audio_used: true,
    confidence_summary: "Steps are clearly visible; seasoning ratios remain uncertain.",
  },
};

describe("DiscoverRecipeView", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("synthesizes recipe via backend API, marks unknowns honestly, and keeps raw frame evidence inside a collapsible drawer", async () => {
    const fetchMock = vi
      .fn()
      // Initial GET /recipe -> not_started
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          video_id: "vid-discover-1",
          status: "not_started",
        }),
      })
      // Auto POST /synthesize-recipe -> queued
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          video_id: "vid-discover-1",
          recipe_id: "rec-1",
          status: "queued",
        }),
      })
      // Immediate GET /recipe -> completed
      .mockResolvedValueOnce({
        ok: true,
        json: async () => SYNTHESIZED_RECIPE_PAYLOAD,
      });

    vi.stubGlobal("fetch", fetchMock);

    const onBackToAnalyse = vi.fn();
    const onOpenEvidence = vi.fn();
    const onStartNewVideo = vi.fn();

    render(
      <DiscoverRecipeView
        video={SAMPLE_VIDEO}
        mediaProcessing={SAMPLE_MEDIA}
        visualAnalysis={SAMPLE_VISUAL}
        transcription={null}
        onBackToAnalyse={onBackToAnalyse}
        onOpenEvidence={onOpenEvidence}
        onStartNewVideo={onStartNewVideo}
      />
    );

    await waitFor(() => {
      expect(
        screen.getByRole("heading", { name: "Pan-Seared Paneer Tikka" })
      ).toBeInTheDocument();
    });

    expect(
      screen.getByText(/Golden pan-seared paneer cubes cooked over a cast-iron skillet\./)
    ).toBeInTheDocument();
    expect(screen.getAllByText("Unknown").length).toBe(3);
    expect(screen.getByText(/200 g/)).toBeInTheDocument();
    expect(screen.getByText("Preheat skillet")).toBeInTheDocument();
    expect(screen.getByText("Sear paneer cubes")).toBeInTheDocument();
    expect(
      screen.getByText(/Spoken audio was unavailable, so marinade proportions/i)
    ).toBeInTheDocument();

    // Raw frame evidence is kept off Discover and lives on its own Analysis & Evidence page
    expect(
      screen.queryByText(/Skillet heats up before paneer is placed\./)
    ).not.toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("button", { name: /analysis & evidence/i })
    );
    expect(onOpenEvidence).toHaveBeenCalledTimes(1);

    // Interactive Mise-en-Place ingredient checklist toggles gathered state
    const paneerCheckbox = screen.getByRole("checkbox", {
      name: /mark paneer cubes as gathered/i,
    });
    expect(paneerCheckbox).toHaveAttribute("aria-checked", "false");
    fireEvent.click(paneerCheckbox);
    expect(paneerCheckbox).toHaveAttribute("aria-checked", "true");

    // Copy Recipe formats structured text to clipboard
    const writeTextMock = vi.fn().mockResolvedValue(undefined);
    vi.stubGlobal("navigator", {
      ...navigator,
      clipboard: { writeText: writeTextMock },
    });
    fireEvent.click(screen.getByRole("button", { name: /copy recipe/i }));
    await waitFor(() => {
      expect(writeTextMock).toHaveBeenCalledTimes(1);
    });
    expect(writeTextMock.mock.calls[0][0]).toContain("Pan-Seared Paneer Tikka");

    fireEvent.click(screen.getByRole("button", { name: /previous page/i }));
    expect(onBackToAnalyse).toHaveBeenCalledTimes(1);

    fireEvent.click(
      screen.getByRole("button", { name: /analyze another video/i })
    );
    expect(onStartNewVideo).toHaveBeenCalledTimes(1);
  });

  it("displays synthesis error alert and retry button on failure", async () => {
    const fetchMock = vi.fn().mockResolvedValueOnce({
      ok: true,
      json: async () => ({
        video_id: "vid-discover-1",
        status: "failed",
        error_code: "gemini_timeout",
        error_message: "Gemini API request timed out while synthesizing recipe.",
      }),
    });
    vi.stubGlobal("fetch", fetchMock);

    render(
      <DiscoverRecipeView
        video={SAMPLE_VIDEO}
        mediaProcessing={SAMPLE_MEDIA}
        visualAnalysis={SAMPLE_VISUAL}
        transcription={null}
        onBackToAnalyse={vi.fn()}
        onStartNewVideo={vi.fn()}
      />
    );

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(
        "Gemini API request timed out while synthesizing recipe."
      );
    });
    expect(
      screen.getByRole("button", { name: /retry recipe synthesis/i })
    ).toBeInTheDocument();
  });

  it("displays all five recipe-generation stages during active synthesis and polls automatically to completion", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const fetchMock = vi
      .fn()
      // Initial GET /recipe -> synthesizing
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          video_id: "vid-discover-1",
          recipe_id: "rec-1",
          status: "synthesizing",
        }),
      })
      // Poll 1 -> still synthesizing
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          video_id: "vid-discover-1",
          recipe_id: "rec-1",
          status: "synthesizing",
        }),
      })
      // Poll 2 -> completed
      .mockResolvedValueOnce({
        ok: true,
        json: async () => SYNTHESIZED_RECIPE_PAYLOAD,
      });

    vi.stubGlobal("fetch", fetchMock);

    try {
      render(
        <DiscoverRecipeView
          video={SAMPLE_VIDEO}
          mediaProcessing={SAMPLE_MEDIA}
          visualAnalysis={SAMPLE_VISUAL}
          transcription={null}
          onBackToAnalyse={vi.fn()}
          onOpenEvidence={vi.fn()}
          onStartNewVideo={vi.fn()}
        />
      );

      await waitFor(() => {
        expect(
          screen.getByText("Reviewing Cooking Observations")
        ).toBeInTheDocument();
      });
      expect(screen.getByText("Identifying Ingredients")).toBeInTheDocument();
      expect(
        screen.getByText("Understanding Cooking Actions")
      ).toBeInTheDocument();
      expect(
        screen.getByText("Organizing Recipe Instructions")
      ).toBeInTheDocument();
      expect(screen.getByText("Finalizing Your Recipe")).toBeInTheDocument();
      expect(screen.getByText("Auto-updating live")).toBeInTheDocument();

      await vi.advanceTimersByTimeAsync(2200);

      await waitFor(() => {
        expect(
          screen.getByRole("heading", { name: "Pan-Seared Paneer Tikka" })
        ).toBeInTheDocument();
      });
      expect(screen.getByText("Amount uncertain")).toBeInTheDocument();
    } finally {
      vi.useRealTimers();
    }
  });

  it("shows a recovery state when opened without completed analysis", () => {
    const onBackToAnalyse = vi.fn();
    render(
      <DiscoverRecipeView
        video={SAMPLE_VIDEO}
        mediaProcessing={SAMPLE_MEDIA}
        visualAnalysis={{ status: "not_started", results: [] }}
        transcription={null}
        onBackToAnalyse={onBackToAnalyse}
        onStartNewVideo={vi.fn()}
      />
    );

    expect(
      screen.getByRole("heading", { name: /complete analysis first/i })
    ).toBeInTheDocument();
    fireEvent.click(
      screen.getByRole("button", { name: /return to analyse/i })
    );
    expect(onBackToAnalyse).toHaveBeenCalledTimes(1);
  });

  it("supports all six languages, translates without re-analyzing, caches switches, and handles errors cleanly", async () => {
    const tamilPayload = {
      ...SYNTHESIZED_RECIPE_PAYLOAD,
      target_language: "ta",
      language_label: "Tamil",
      cached: false,
      recipe: {
        ...SYNTHESIZED_RECIPE_PAYLOAD.recipe,
        dish_title: "பன்னீர் டிக்கா",
        short_description: "கடாயில் வறுத்த சுவையான பன்னீர் துண்டுகள்.",
        ingredients: [
          {
            ...SYNTHESIZED_RECIPE_PAYLOAD.recipe.ingredients[0],
            name: "பன்னீர் துண்டுகள்",
            preparation_note: "சதுரமாக வெட்டியது",
          },
          {
            ...SYNTHESIZED_RECIPE_PAYLOAD.recipe.ingredients[1],
            name: "எண்ணெய்",
          },
        ],
        instructions: [
          {
            ...SYNTHESIZED_RECIPE_PAYLOAD.recipe.instructions[0],
            title: "கடாயை சூடாக்கவும்",
            instruction: "வாணலியில் சிறிதளவு எண்ணெயை சூடாக்கவும்.",
          },
          {
            ...SYNTHESIZED_RECIPE_PAYLOAD.recipe.instructions[1],
            title: "பன்னீரை வறுக்கவும்",
            instruction: "பன்னீர் துண்டுகளை பொன்னிறமாகும் வரை வறுக்கவும்.",
            uncertainty_note: "மசாலா கலவை உறுதிப்படுத்தப்படவில்லை.",
          },
        ],
        tips_and_uncertainties: ["குரல் பதிவு இல்லாததால் மசாலா அளவு தோராயமானது."],
      },
    };

    const fetchMock = vi.fn((url, opts) => {
      const target = String(url);
      if (target.endsWith("/recipe")) {
        return Promise.resolve({
          ok: true,
          json: async () => SYNTHESIZED_RECIPE_PAYLOAD,
        });
      }
      if (target.includes("/recommendations")) {
        return Promise.resolve({
          ok: true,
          json: async () => ({
            scope: "video:vid-discover-1",
            cached: false,
            based_on_videos_count: 1,
            recommendations: [],
          }),
        });
      }
      if (target.endsWith("/translate-recipe")) {
        const body = JSON.parse(opts.body);
        if (body.target_language === "ta") {
          return Promise.resolve({ ok: true, json: async () => tamilPayload });
        }
        return Promise.resolve({
          ok: false,
          status: 504,
          json: async () => ({
            error: {
              code: "gemini_timeout",
              message: "Translation timed out cleanly.",
            },
          }),
        });
      }
      return Promise.reject(new Error(`Unexpected URL: ${target}`));
    });

    vi.stubGlobal("fetch", fetchMock);

    render(
      <DiscoverRecipeView
        video={SAMPLE_VIDEO}
        mediaProcessing={SAMPLE_MEDIA}
        visualAnalysis={SAMPLE_VISUAL}
        transcription={null}
        onBackToAnalyse={vi.fn()}
        onOpenEvidence={vi.fn()}
        onStartNewVideo={vi.fn()}
      />
    );

    await waitFor(() => {
      expect(
        screen.getByRole("heading", { name: "Pan-Seared Paneer Tikka" })
      ).toBeInTheDocument();
    });

    // All six languages are accessible in the selector
    for (const label of [
      /english/i,
      /tamil/i,
      /hindi/i,
      /kannada/i,
      /marathi/i,
      /malayalam/i,
    ]) {
      expect(screen.getByRole("button", { name: label })).toBeInTheDocument();
    }

    // Switch to Tamil -> invokes POST /translate-recipe once, never re-analyzes video
    fireEvent.click(screen.getByRole("button", { name: /tamil/i }));
    await waitFor(() => {
      expect(
        screen.getByRole("heading", { name: "பன்னீர் டிக்கா" })
      ).toBeInTheDocument();
    });
    expect(screen.getByText(/200 g/)).toBeInTheDocument();
    expect(screen.getAllByText("00:00").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText("பன்னீர் துண்டுகள்")).toBeInTheDocument();

    // Switch back to English -> zero extra network calls, original preserved
    const callCountAfterTamil = fetchMock.mock.calls.length;
    fireEvent.click(screen.getByRole("button", { name: /english/i }));
    expect(
      screen.getByRole("heading", { name: "Pan-Seared Paneer Tikka" })
    ).toBeInTheDocument();
    expect(fetchMock.mock.calls.length).toBe(callCountAfterTamil);

    // Switch back to Tamil -> uses cached translation with zero extra API requests
    fireEvent.click(screen.getByRole("button", { name: /tamil/i }));
    expect(
      screen.getByRole("heading", { name: "பன்னீர் டிக்கா" })
    ).toBeInTheDocument();
    expect(fetchMock.mock.calls.length).toBe(callCountAfterTamil);

    // Switch to Hindi (mocked timeout error) -> displays error + retry + keeps usable state
    fireEvent.click(screen.getByRole("button", { name: /hindi/i }));
    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(
        "Translation timed out cleanly."
      );
    });
    expect(screen.getByRole("button", { name: /^retry$/i })).toBeInTheDocument();

    // Never triggered any video re-analysis endpoints
    const urls = fetchMock.mock.calls.map(([u]) => String(u));
    expect(urls.some((u) => u.includes("/process"))).toBe(false);
    expect(urls.some((u) => u.includes("/analyze-visuals"))).toBe(false);
    expect(urls.some((u) => u.includes("/upload"))).toBe(false);
  });
});
