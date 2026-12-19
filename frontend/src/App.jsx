import { useCallback, useEffect, useRef, useState } from "react";
import { Loader2 } from "lucide-react";
import {
  confirmPasswordReset,
  fetchCurrentUser,
  fetchHealth,
  fetchMediaProcessingStatus,
  fetchTranscriptionStatus,
  fetchVideoMetadata,
  fetchVisualAnalysisStatus,
  hasAuthSessionCookie,
  loginUser,
  logoutUser,
  registerUnauthorizedListener,
  registerUser,
  requestPasswordReset,
  resendVerificationEmail,
  verifyEmailToken,
} from "./api/client";
import { EmailVerificationPage } from "./components/auth/EmailVerificationPage";
import { LoginPage } from "./components/auth/LoginPage";
import { PasswordRecoveryPage } from "./components/auth/PasswordRecoveryPage";
import { RegisterPage } from "./components/auth/RegisterPage";
import { DashboardPage } from "./components/dashboard/DashboardPage";
import { LandingPage } from "./components/landing/LandingPage";
import { Header } from "./components/layout/Header";
import { StudioWorkspace } from "./components/workspace/StudioWorkspace";

import { DeveloperDiagnosticsPage } from "./components/system/DeveloperDiagnosticsPage";

function resolveRouteFromHash(hash) {
  const [rawPath, rawQuery = ""] = (hash || "").split("?");
  const params = new URLSearchParams(rawQuery);
  const authToken = params.get("token") || "";
  const authState = params.get("state") || "";
  const authEmail = params.get("email") || "";

  if (rawPath === "#/login") {
    return { view: "login", studioStep: "upload" };
  }
  if (rawPath === "#/register") {
    return { view: "register", studioStep: "upload" };
  }
  if (rawPath === "#/verify-email") {
    return {
      view: "verify-email",
      studioStep: "upload",
      authToken,
      authState,
      authEmail,
    };
  }
  if (rawPath === "#/forgot-password") {
    return {
      view: "forgot-password",
      studioStep: "upload",
      authToken,
      authState,
    };
  }
  if (rawPath === "#/reset-password") {
    return {
      view: "reset-password",
      studioStep: "upload",
      authToken,
      authState,
    };
  }
  if (rawPath === "#/dev") {
    return { view: "dev", studioStep: "upload" };
  }
  if (rawPath === "#/dashboard") {
    return { view: "dashboard", studioStep: "upload" };
  }
  if (rawPath === "#/studio/background" || rawPath === "#/background") {
    return { view: "studio", studioStep: "background" };
  }
  if (rawPath === "#/studio/evidence") {
    return { view: "studio", studioStep: "evidence" };
  }
  if (rawPath === "#/studio/discover") {
    return { view: "studio", studioStep: "discover" };
  }
  if (rawPath === "#/studio/analyse" || rawPath.startsWith("#/studio/analyse/")) {
    return { view: "studio", studioStep: "analyse" };
  }
  if (rawPath === "#/studio" || rawPath.startsWith("#/studio/")) {
    return { view: "studio", studioStep: "upload" };
  }
  return { view: "landing", studioStep: "upload" };
}

function safeScrollToTop() {
  if (typeof window.scrollTo === "function") {
    window.scrollTo({ top: 0, behavior: "smooth" });
  }
}

function scrollToSection(sectionId) {
  if (!sectionId) {
    safeScrollToTop();
    return;
  }
  const el = document.getElementById(sectionId);
  if (el && typeof el.scrollIntoView === "function") {
    el.scrollIntoView({ behavior: "smooth", block: "start" });
  }
}

export default function App() {
  const [status, setStatus] = useState("loading");
  const [healthData, setHealthData] = useState(null);
  const [errorMessage, setErrorMessage] = useState("");
  const [route, setRoute] = useState(() =>
    resolveRouteFromHash(window.location.hash)
  );
  const [historicalSession, setHistoricalSession] = useState(null);
  const [resetSessionKey, setResetSessionKey] = useState(0);
  const [studioOrigin, setStudioOrigin] = useState(null);
  const [dashboardState, setDashboardState] = useState({
    searchInput: "",
    appliedSearch: "",
    statusFilter: "all",
    offset: 0,
    scrollY: 0,
  });
  const [activeSessionInfo, setActiveSessionInfo] = useState({
    videoId: null,
    language: "en",
  });
  const [currentUser, setCurrentUser] = useState(null);
  const [authStatus, setAuthStatus] = useState("unknown"); // unknown | checking | authenticated | unauthenticated
  const authStatusRef = useRef(authStatus);
  authStatusRef.current = authStatus;
  const [postLoginHash, setPostLoginHash] = useState("");
  const [authNotice, setAuthNotice] = useState("");
  const [verifyBanner, setVerifyBanner] = useState("");

  const isProtectedView = route.view === "dashboard" || route.view === "studio";

  const clearPrivateSessionState = useCallback(() => {
    setHistoricalSession(null);
    setStudioOrigin(null);
    setResetSessionKey((prev) => prev + 1);
    setActiveSessionInfo({ videoId: null, language: "en" });
    setDashboardState({
      searchInput: "",
      appliedSearch: "",
      statusFilter: "all",
      offset: 0,
      scrollY: 0,
    });
  }, []);

  const hydrateCurrentUser = useCallback(async (signal) => {
    setAuthStatus((prev) => (prev === "authenticated" ? prev : "checking"));
    try {
      const user = await fetchCurrentUser({ signal });
      if (user && user.user_id) {
        setCurrentUser(user);
        setAuthStatus("authenticated");
        return user;
      }
      setCurrentUser(null);
      setAuthStatus("unauthenticated");
      return null;
    } catch (err) {
      if (err?.name === "AbortError") {
        setAuthStatus((prev) => (prev === "checking" ? "unknown" : prev));
        return null;
      }
      setCurrentUser(null);
      setAuthStatus("unauthenticated");
      return null;
    }
  }, []);

  const checkHealth = useCallback(async (signal) => {
    setStatus("loading");
    setErrorMessage("");
    try {
      const data = await fetchHealth({ signal });
      setHealthData(data);
      setStatus("connected");
    } catch (err) {
      if (err.name === "AbortError") {
        return;
      }
      setHealthData(null);
      setErrorMessage(err.message || "Unexpected error contacting backend.");
      setStatus("error");
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    checkHealth(controller.signal);
    return () => controller.abort();
  }, [checkHealth]);

  useEffect(() => {
    const shouldCheckAuth = hasAuthSessionCookie() || isProtectedView;
    const currentStatus = authStatusRef.current;
    if (
      !shouldCheckAuth ||
      currentStatus === "authenticated" ||
      currentStatus === "unauthenticated"
    ) {
      return undefined;
    }
    const controller = new AbortController();
    hydrateCurrentUser(controller.signal);
    return () => controller.abort();
  }, [hydrateCurrentUser, isProtectedView]);

  useEffect(() => {
    if (isProtectedView && authStatus === "unauthenticated") {
      const currentHash = window.location.hash || "#/studio";
      setPostLoginHash((prev) => prev || currentHash);
      setAuthNotice(
        "Sign in with your verified Andaaz Se account to upload cooking videos and access your private recipes."
      );
    }
  }, [authStatus, isProtectedView]);

  useEffect(() => {
    return registerUnauthorizedListener(() => {
      setCurrentUser(null);
      setAuthStatus("unauthenticated");
      clearPrivateSessionState();
      const target = window.location.hash;
      if (target && (target.startsWith("#/studio") || target === "#/dashboard")) {
        setPostLoginHash(target);
      }
      setAuthNotice("Your session expired or requires sign in. Please log in to continue.");
      if (window.location.hash !== "#/login") {
        window.location.hash = "#/login";
      }
      setRoute({ view: "login", studioStep: "upload" });
    });
  }, [clearPrivateSessionState]);

  useEffect(() => {
    const handleHashChange = () => {
      const hash = window.location.hash;
      const nextRoute = resolveRouteFromHash(hash);
      setRoute(nextRoute);

      if (nextRoute.view === "landing") {
        const sectionId =
          hash === "#how-it-works" || hash === "#features"
            ? hash.slice(1)
            : null;
        window.setTimeout(() => scrollToSection(sectionId), 20);
      } else if (nextRoute.view !== "dashboard") {
        safeScrollToTop();
      }
    };

    window.addEventListener("hashchange", handleHashChange);
    return () => window.removeEventListener("hashchange", handleHashChange);
  }, []);

  const navigateToStudio = useCallback((step = "upload") => {
    const targetHash =
      step === "background"
        ? "#/studio/background"
        : step === "evidence"
          ? "#/studio/evidence"
          : step === "discover"
            ? "#/studio/discover"
            : step === "analyse"
              ? "#/studio/analyse"
              : "#/studio";
    if (window.location.hash !== targetHash) {
      window.location.hash = targetHash;
    }
    setRoute({ view: "studio", studioStep: step });
    safeScrollToTop();
  }, []);

  const navigateToAuth = useCallback((targetHash) => {
    if (window.location.hash !== targetHash) {
      window.location.hash = targetHash;
    }
    setRoute(resolveRouteFromHash(targetHash));
    safeScrollToTop();
  }, []);

  const handleLoginSubmit = useCallback(
    async ({ email, password, rememberMe }) => {
      const res = await loginUser({ email, password, rememberMe });
      setCurrentUser(res.user);
      setAuthStatus("authenticated");
      setAuthNotice("");
      const destination =
        postLoginHash &&
        (postLoginHash.startsWith("#/studio") || postLoginHash === "#/dashboard")
          ? postLoginHash
          : "#/dashboard";
      setPostLoginHash("");
      if (window.location.hash !== destination) {
        window.location.hash = destination;
      }
      setRoute(resolveRouteFromHash(destination));
      safeScrollToTop();
    },
    [postLoginHash]
  );

  const handleRegisterSubmit = useCallback(
    async ({ fullName, email, password }) => {
      const res = await registerUser({
        fullName,
        email,
        password,
        confirmPassword: password,
      });
      if (res.verification_required === false) {
        const loginRes = await loginUser({
          email,
          password,
          rememberMe: true,
        });
        setCurrentUser(loginRes.user);
        setAuthStatus("authenticated");
        setAuthNotice("");
        const destination =
          postLoginHash &&
          (postLoginHash.startsWith("#/studio") || postLoginHash === "#/dashboard")
            ? postLoginHash
            : "#/studio";
        setPostLoginHash("");
        if (window.location.hash !== destination) {
          window.location.hash = destination;
        }
        setRoute(resolveRouteFromHash(destination));
        safeScrollToTop();
        return;
      }
      setVerifyBanner(res.message || "");
      const nextState = res.verification_email_sent ? "sent" : "pending";
      navigateToAuth(
        `#/verify-email?state=${nextState}&email=${encodeURIComponent(res.user.email)}`
      );
    },
    [navigateToAuth, postLoginHash]
  );

  const handleLogout = useCallback(async () => {
    try {
      await logoutUser();
    } catch {
      // Clear local session state even if server session already expired
    } finally {
      setCurrentUser(null);
      setAuthStatus("unauthenticated");
      setPostLoginHash("");
      setAuthNotice("");
      clearPrivateSessionState();
      navigateToAuth("#/login");
    }
  }, [clearPrivateSessionState, navigateToAuth]);

  const navigateToLanding = useCallback((sectionId = null) => {
    const targetHash = sectionId ? `#${sectionId}` : "#/";
    if (window.location.hash !== targetHash) {
      window.location.hash = targetHash;
    }
    setRoute({ view: "landing", studioStep: "upload" });
    window.setTimeout(() => scrollToSection(sectionId), 20);
  }, []);

  const navigateToDashboard = useCallback(
    ({ preserveScroll = false } = {}) => {
      if (window.location.hash !== "#/dashboard") {
        window.location.hash = "#/dashboard";
      }
      setRoute({ view: "dashboard", studioStep: "upload" });
      if (!preserveScroll) {
        setDashboardState((prev) => ({ ...prev, scrollY: 0 }));
        safeScrollToTop();
      }
    },
    []
  );

  const handleStartNewAnalysis = useCallback(() => {
    setHistoricalSession(null);
    setStudioOrigin(null);
    setResetSessionKey((prev) => prev + 1);
    navigateToStudio("upload");
  }, [navigateToStudio]);

  const handleOpenHistoricalSession = useCallback(
    (sessionBundle, targetStep = "discover") => {
      setHistoricalSession(sessionBundle);
      setStudioOrigin({ view: "dashboard", entryStep: targetStep });
      navigateToStudio(targetStep);
    },
    [navigateToStudio]
  );

  const handleReturnFromStudioToOrigin = useCallback(() => {
    if (studioOrigin?.view === "dashboard") {
      navigateToDashboard({ preserveScroll: true });
      return;
    }
    navigateToLanding();
  }, [studioOrigin, navigateToDashboard, navigateToLanding]);

  const handleOpenReferenceVideo = useCallback(
    async (videoId) => {
      if (!videoId) return;
      try {
        const [video, mediaProcessing, visualAnalysis, transcription] =
          await Promise.all([
            fetchVideoMetadata(videoId),
            fetchMediaProcessingStatus(videoId).catch(() => null),
            fetchVisualAnalysisStatus(videoId).catch(() => null),
            fetchTranscriptionStatus(videoId).catch(() => null),
          ]);
        const selectedMode =
          transcription?.status === "completed" ? "complete" : "visual";
        setHistoricalSession({
          key: `${videoId}-${Date.now()}`,
          video,
          mediaProcessing,
          visualAnalysis,
          transcription,
          selectedMode,
          preferredLanguage: "en",
        });
        navigateToStudio("discover");
      } catch {
        // Non-blocking if referenced video lookup fails transiently
      }
    },
    [navigateToStudio]
  );

  const showAuthGateLoader =
    isProtectedView && (authStatus === "checking" || authStatus === "unknown");
  const showAuthGateLogin = isProtectedView && authStatus === "unauthenticated";

  return (
    <div className="relative z-10 min-h-screen text-ink">
      {route.view !== "login" && !showAuthGateLogin && (
        <Header
          healthState={status}
          activeView={route.view}
          studioStep={route.studioStep}
          currentUser={currentUser}
          onNavigateLanding={navigateToLanding}
          onNavigateStudio={(step = "upload") => {
            if (step === "upload") {
              setStudioOrigin(null);
            }
            navigateToStudio(step);
          }}
          onNavigateDashboard={() =>
            navigateToDashboard({ preserveScroll: false })
          }
          onNavigateLogin={() => {
            setAuthNotice("");
            navigateToAuth("#/login");
          }}
          onLogout={handleLogout}
        />
      )}

      {(route.view === "login" || showAuthGateLogin) && (
        <LoginPage
          infoBanner={authNotice}
          onSubmit={handleLoginSubmit}
          onNavigateRegister={() => navigateToAuth("#/register")}
          onNavigateForgotPassword={() => navigateToAuth("#/forgot-password")}
          onNavigateVerify={(unverifiedEmail) =>
            navigateToAuth(
              `#/verify-email?state=pending&email=${encodeURIComponent(unverifiedEmail || "")}`
            )
          }
          onNavigateLanding={() => navigateToLanding()}
        />
      )}

      {showAuthGateLoader && (
        <main className="mx-auto flex min-h-[60vh] max-w-md items-center justify-center px-4">
          <div className="flex items-center gap-3 rounded-2xl border border-border bg-surface px-6 py-4 text-sm font-medium text-ink shadow-editorial">
            <Loader2 className="h-4 w-4 animate-spin text-accent-dark" aria-hidden="true" />
            <span>Checking your session...</span>
          </div>
        </main>
      )}

      {route.view === "register" && (
        <RegisterPage
          onSubmit={handleRegisterSubmit}
          onNavigateLogin={() => navigateToAuth("#/login")}
        />
      )}

      {route.view === "verify-email" && (
        <EmailVerificationPage
          key={`${route.authState || "pending"}-${route.authToken || "none"}`}
          initialState={route.authState || "pending"}
          email={route.authEmail || ""}
          token={route.authToken || ""}
          statusBanner={verifyBanner}
          onVerifyToken={verifyEmailToken}
          onResendVerification={resendVerificationEmail}
          onNavigateLogin={() => navigateToAuth("#/login")}
          onNavigateRegister={() => navigateToAuth("#/register")}
        />
      )}

      {route.view === "forgot-password" && (
        <PasswordRecoveryPage
          key={`forgot-${route.authState || "forgot"}`}
          initialState={route.authState || "forgot"}
          onRequestReset={requestPasswordReset}
          onNavigateLogin={() => navigateToAuth("#/login")}
          onNavigateForgotPassword={() => navigateToAuth("#/forgot-password")}
        />
      )}

      {route.view === "reset-password" && (
        <PasswordRecoveryPage
          key={`reset-${route.authState || "reset"}-${route.authToken || "none"}`}
          initialState={route.authState || "reset"}
          resetToken={route.authToken || ""}
          onConfirmReset={({ token, newPassword }) =>
            confirmPasswordReset({
              token,
              newPassword,
              confirmPassword: newPassword,
            })
          }
          onNavigateLogin={() => navigateToAuth("#/login")}
          onNavigateForgotPassword={() => navigateToAuth("#/forgot-password")}
        />
      )}

      {route.view === "landing" && (
        <LandingPage
          onNavigateLanding={navigateToLanding}
          onNavigateStudio={() => {
            setStudioOrigin(null);
            navigateToStudio("upload");
          }}
        />
      )}

      {route.view === "dashboard" && authStatus === "authenticated" && (
        <DashboardPage
          isActive={route.view === "dashboard"}
          activeSessionVideoId={activeSessionInfo.videoId}
          activeSessionLanguage={activeSessionInfo.language}
          persistedState={dashboardState}
          onPersistedStateChange={setDashboardState}
          onStartNewAnalysis={handleStartNewAnalysis}
          onOpenHistoricalSession={handleOpenHistoricalSession}
          onPreviousPage={() => navigateToLanding()}
        />
      )}

      {authStatus === "authenticated" && (
        <div
          hidden={route.view !== "studio"}
          className={route.view === "studio" ? "block" : "hidden"}
          aria-hidden={route.view !== "studio"}
        >
          <StudioWorkspace
            status={status}
            healthData={healthData}
            errorMessage={errorMessage}
            studioStep={route.studioStep}
            historicalSession={historicalSession}
            resetSessionKey={resetSessionKey}
            entryOrigin={studioOrigin}
            onReturnToOrigin={handleReturnFromStudioToOrigin}
            onClearOrigin={() => setStudioOrigin(null)}
            onOpenReferenceVideo={handleOpenReferenceVideo}
            onSessionStateChange={setActiveSessionInfo}
            onStepChange={(nextStep) => navigateToStudio(nextStep)}
            onRefreshHealth={() => checkHealth()}
            onBackToLanding={() => navigateToLanding()}
          />
        </div>
      )}

      {route.view === "dev" && (
        <DeveloperDiagnosticsPage
          status={status}
          healthData={healthData}
          errorMessage={errorMessage}
          onRefreshHealth={() => checkHealth()}
          onNavigateLanding={() => navigateToLanding()}
          onNavigateStudio={() => navigateToStudio("upload")}
        />
      )}
    </div>
  );
}
