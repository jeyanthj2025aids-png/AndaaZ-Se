/**
 * Derive real frontend capability availability from backend health metadata and
 * environment configuration without fabricating unavailable integrations.
 */
export function resolveAnalysisCapabilities(healthData, runtimeAudioOverride = null) {
  const backendAudioCap = healthData?.capabilities?.audio;
  const backendVisualCap = healthData?.capabilities?.visual;

  const envAudioEnabled =
    import.meta.env.VITE_AUDIO_TRANSCRIBE_ENABLED === "true";

  const audioAvailable =
    runtimeAudioOverride !== null
      ? runtimeAudioOverride
      : typeof backendAudioCap?.available === "boolean"
        ? backendAudioCap.available
        : envAudioEnabled;

  const visualAvailable =
    typeof backendVisualCap?.available === "boolean"
      ? backendVisualCap.available
      : healthData
        ? healthData?.modules?.ai_provider === "gemini"
        : true;

  const audioReason =
    backendAudioCap?.reason ||
    "Audio analysis is temporarily unavailable because Amazon Transcribe (AWS S3 bucket and credentials) is not configured.";

  const visualReason =
    backendVisualCap?.reason ||
    "Uses Gemini Vision on extracted video frames to detect ingredients, utensils, and cooking actions.";

  const completeAvailable = audioAvailable && visualAvailable;
  const completeReason = completeAvailable
    ? "Combines spoken transcript cues with frame-by-frame visual intelligence."
    : !audioAvailable
      ? "Unavailable while Audio Intelligence is offline. Select Visual Intelligence to analyze frames now."
      : "Unavailable until Visual Intelligence is configured.";

  return {
    audio: {
      available: audioAvailable,
      reason: audioReason,
    },
    visual: {
      available: visualAvailable,
      reason: visualReason,
    },
    complete: {
      available: completeAvailable,
      reason: completeReason,
    },
  };
}
