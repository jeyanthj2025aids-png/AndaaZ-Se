import { Footer } from "../layout/Footer";
import { FeaturesSection } from "./FeaturesSection";
import { FinalCtaSection } from "./FinalCtaSection";
import { HeroSection } from "./HeroSection";
import { HowItWorksSection } from "./HowItWorksSection";

export function LandingPage({ onNavigateLanding, onNavigateStudio }) {
  return (
    <>
      <main>
        <HeroSection
          onNavigateStudio={onNavigateStudio}
          onNavigateSection={onNavigateLanding}
        />
        <HowItWorksSection />
        <FeaturesSection />
        <FinalCtaSection onNavigateStudio={onNavigateStudio} />
      </main>
      <Footer
        onNavigateLanding={onNavigateLanding}
        onNavigateStudio={onNavigateStudio}
      />
    </>
  );
}
