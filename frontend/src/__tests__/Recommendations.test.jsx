import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { DietaryPreferencesPanel } from "../components/recommendations/DietaryPreferencesPanel";
import { RecommendationsSection } from "../components/recommendations/RecommendationsSection";

describe("Recommendations UI & Dietary Preferences", () => {
  it("supports adding, saving, and clearing optional dietary preferences without assuming defaults", async () => {
    const onSavePreferences = vi.fn().mockResolvedValue(true);
    const onClearPreferences = vi.fn().mockResolvedValue(undefined);

    render(
      <DietaryPreferencesPanel
        preferences={{
          dietary_tags: [],
          excluded_ingredients: [],
          preferred_cuisines: [],
        }}
        onSavePreferences={onSavePreferences}
        onClearPreferences={onClearPreferences}
      />
    );

    expect(
      screen.getByText(/never assumes dietary restrictions or allergies/i)
    ).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Dietary Tags"), {
      target: { value: "Vegetarian" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Add Dietary Tags" }));

    fireEvent.change(screen.getByLabelText("Excluded Ingredients"), {
      target: { value: "Peanuts" },
    });
    fireEvent.click(
      screen.getByRole("button", { name: "Add Excluded Ingredients" })
    );

    fireEvent.click(screen.getByRole("button", { name: /save preferences/i }));

    expect(onSavePreferences).toHaveBeenCalledWith({
      dietary_tags: ["Vegetarian"],
      excluded_ingredients: ["Peanuts"],
      preferred_cuisines: [],
    });

    fireEvent.click(screen.getByRole("button", { name: /clear preferences/i }));
    expect(onClearPreferences).toHaveBeenCalledTimes(1);
  });

  it("renders activity-grounded recommendations, filters categories, distinguishes AI ingredients, and handles empty/error states", () => {
    const onOpenSourceVideo = vi.fn();
    const onRefresh = vi.fn();

    const sampleData = {
      scope: "dashboard",
      cached: true,
      based_on_videos_count: 3,
      recommendations: [
        {
          title: "Kadai Paneer",
          description: "Spiced paneer simmered with bell peppers.",
          category: "recommended_for_you",
          matched_historical_ingredients: ["paneer cubes"],
          suggested_dish_ingredients: ["paneer", "bell pepper", "coriander seeds"],
          matched_search_queries: ["Paneer"],
          reason: "Suggested from your paneer videos and recent search.",
          source_video_ids: ["vid-1"],
          source_titles: ["Pan-Seared Paneer Tikka"],
        },
        {
          title: "Cumin Jeera Aloo",
          description: "Tempered potatoes with roasted cumin.",
          category: "ingredient_based",
          matched_historical_ingredients: ["cumin seeds"],
          suggested_dish_ingredients: ["potatoes", "cumin seeds"],
          matched_search_queries: [],
          reason: "Matches cumin seeds from your tempering video.",
          source_video_ids: ["vid-2"],
          source_titles: ["Tempered Cumin Base"],
        },
      ],
    };

    const { rerender } = render(
      <RecommendationsSection
        data={sampleData}
        onRefresh={onRefresh}
        onOpenSourceVideo={onOpenSourceVideo}
      />
    );

    expect(screen.getByText("Based on 3 analyzed videos")).toBeInTheDocument();
    expect(screen.getByText("Cached")).toBeInTheDocument();
    expect(screen.getByText("Kadai Paneer")).toBeInTheDocument();
    expect(screen.getByText("Cumin Jeera Aloo")).toBeInTheDocument();
    expect(screen.getByText("Search: Paneer")).toBeInTheDocument();
    expect(
      screen.getAllByText("AI-Suggested Dish Ingredients").length
    ).toBe(2);

    // Filter to Ingredient-Based only
    fireEvent.click(screen.getByRole("button", { name: "Ingredient-Based" }));
    expect(screen.queryByText("Kadai Paneer")).not.toBeInTheDocument();
    expect(screen.getByText("Cumin Jeera Aloo")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /open reference dish/i }));
    expect(onOpenSourceVideo).toHaveBeenCalledWith("vid-2");

    fireEvent.click(
      screen.getByRole("button", { name: /refresh suggestions/i })
    );
    expect(onRefresh).toHaveBeenCalledTimes(1);

    // Cold-start honest empty state
    rerender(
      <RecommendationsSection
        data={{
          scope: "dashboard",
          based_on_videos_count: 0,
          recommendations: [],
          empty_reason: "Upload and analyze a video first.",
        }}
      />
    );
    expect(
      screen.getByText("No recommendations available yet")
    ).toBeInTheDocument();
    expect(
      screen.getByText("Upload and analyze a video first.")
    ).toBeInTheDocument();

    // Error state with Retry button
    const onRetry = vi.fn();
    rerender(
      <RecommendationsSection
        errorMessage="Gemini rate limit exceeded."
        onRetry={onRetry}
      />
    );
    expect(screen.getByRole("alert")).toHaveTextContent(
      "Gemini rate limit exceeded."
    );
    fireEvent.click(screen.getByRole("button", { name: /^retry$/i }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });
});
