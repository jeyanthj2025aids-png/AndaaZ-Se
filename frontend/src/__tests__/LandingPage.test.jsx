import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { LandingPage } from "../components/landing/LandingPage";

describe("LandingPage", () => {
  it("renders hero, how-it-works, features, final CTA, footer, and honest messaging", () => {
    const onNavigateLanding = vi.fn();
    const onNavigateStudio = vi.fn();

    render(
      <LandingPage
        onNavigateLanding={onNavigateLanding}
        onNavigateStudio={onNavigateStudio}
      />
    );

    expect(
      screen.getByRole("heading", { name: /every pinch, temper, and simmer/i })
    ).toBeInTheDocument();
    expect(
      screen.getByRole("heading", {
        name: /from raw kitchen footage to structured visual notes/i,
      })
    ).toBeInTheDocument();
    expect(
      screen.getByRole("heading", {
        name: /thoughtful culinary analysis without guesswork/i,
      })
    ).toBeInTheDocument();
    expect(
      screen.getByRole("heading", {
        name: /open the studio and analyze your cooking video/i,
      })
    ).toBeInTheDocument();

    // Local photography assets rendered with descriptive alt text
    expect(screen.getAllByRole("img")).toHaveLength(3);

    // Honest staged messaging for AWS Transcribe
    expect(screen.getByText(/AWS Integration Staged/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("link", { name: /get started in studio/i }));
    expect(onNavigateStudio).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole("link", { name: /features/i }));
    expect(onNavigateLanding).toHaveBeenCalledWith("features");
  });
});
