import { useState } from "react";
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  Eye,
  EyeOff,
  Flame,
  Leaf,
  Loader2,
  Lock,
  Mail,
} from "lucide-react";
import { isValidEmail } from "../../utils/passwordStrength";

export function LoginPage({
  onSubmit,
  onNavigateRegister,
  onNavigateForgotPassword,
  onNavigateVerify,
  onNavigateLanding,
  isSubmitting: externalSubmitting = false,
  serverError = "",
  infoBanner = "",
}) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [rememberMe, setRememberMe] = useState(true);
  const [validationError, setValidationError] = useState("");
  const [unverifiedEmail, setUnverifiedEmail] = useState("");
  const [noticeMessage, setNoticeMessage] = useState("");
  const [internalSubmitting, setInternalSubmitting] = useState(false);

  const isSubmitting = externalSubmitting || internalSubmitting;
  const activeError = serverError || validationError;

  const handleFormSubmit = async (event) => {
    event.preventDefault();
    setValidationError("");
    setUnverifiedEmail("");
    setNoticeMessage("");

    const trimmedEmail = email.trim();
    if (!isValidEmail(trimmedEmail)) {
      setValidationError("Enter a valid email address to continue.");
      return;
    }
    if (!password) {
      setValidationError("Enter your Andaaz Se account password.");
      return;
    }

    if (typeof onSubmit === "function") {
      try {
        setInternalSubmitting(true);
        await onSubmit({
          email: trimmedEmail,
          password,
          rememberMe,
        });
      } catch (err) {
        if (err?.code === "email_not_verified") {
          setUnverifiedEmail(trimmedEmail);
        }
        setValidationError(
          err?.message || "Unable to sign in right now. Please try again."
        );
      } finally {
        setInternalSubmitting(false);
      }
      return;
    }

    setNoticeMessage(
      "Authentication API integration is scheduled for the next backend step. Your credentials were not transmitted or simulated."
    );
  };

  return (
    <main
      aria-label="Sign in to Andaaz Se"
      className="relative flex min-h-screen flex-col justify-between overflow-x-hidden bg-[#0E221A] text-[#F4F7F2]"
    >
      {/* Botanical leaf photography backdrop */}
      <div
        aria-hidden="true"
        className="pointer-events-none fixed inset-0 z-0 bg-cover bg-center bg-no-repeat"
        style={{ backgroundImage: "url('/images/login-botanical.jpg')" }}
      />
      {/* Rich botanical green atmospheric depth overlays */}
      <div
        aria-hidden="true"
        className="pointer-events-none fixed inset-0 z-0"
        style={{
          background:
            "radial-gradient(circle at 22% 18%, rgba(72, 133, 98, 0.28), transparent 52%), radial-gradient(circle at 80% 82%, rgba(44, 96, 70, 0.34), transparent 56%), linear-gradient(155deg, rgba(11, 31, 24, 0.72) 0%, rgba(16, 44, 34, 0.62) 52%, rgba(10, 26, 20, 0.8) 100%)",
        }}
      />

      {/* Top minimal botanical bar */}
      <div className="relative z-10 mx-auto flex w-full max-w-6xl items-center justify-between px-4 pt-5 sm:px-6 lg:px-8">
        <a
          href="#/"
          onClick={(e) => {
            if (onNavigateLanding) {
              e.preventDefault();
              onNavigateLanding();
            }
          }}
          className="inline-flex items-center gap-2 rounded-full border border-[#B8D8C6]/25 bg-[#122D23]/65 px-3.5 py-1.5 text-xs font-medium text-[#E4EFE7] backdrop-blur-md transition-colors hover:border-[#B8D8C6]/50 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-[#A8D5BA]"
        >
          <ArrowLeft className="h-3.5 w-3.5 text-[#9FD0B3]" aria-hidden="true" />
          <span>Back to Overview</span>
        </a>

        <span className="hidden items-center gap-1.5 rounded-full border border-[#B8D8C6]/20 bg-[#122D23]/55 px-3 py-1 text-[11px] font-medium tracking-[0.16em] text-[#CFE3D6] uppercase backdrop-blur-md sm:inline-flex">
          <Leaf className="h-3 w-3 text-[#9FD0B3]" aria-hidden="true" />
          <span>Botanical Kitchen Access</span>
        </span>
      </div>

      {/* Centered translucent botanical glass login card */}
      <div className="relative z-10 mx-auto flex w-full max-w-md flex-1 items-center justify-center px-4 py-8 sm:px-6 sm:py-12">
        <section
          aria-labelledby="login-heading"
          className="relative w-full overflow-hidden rounded-[28px] border border-[#CFE4D7]/25 bg-[#112B22]/75 p-6 shadow-[0_28px_70px_-18px_rgba(4,16,12,0.75)] backdrop-blur-xl sm:p-8"
        >
          {/* Delicate botanical corner leaf accents inside card rim */}
          <svg
            aria-hidden="true"
            viewBox="0 0 120 120"
            className="pointer-events-none absolute -right-5 -top-5 h-28 w-28 text-[#8EC4A3]/15"
            fill="none"
          >
            <path
              d="M98 18C68 20 42 42 36 78C64 76 92 54 98 18Z"
              stroke="currentColor"
              strokeWidth="1.5"
              fill="currentColor"
              fillOpacity="0.22"
            />
            <path
              d="M98 18C76 42 58 60 36 78"
              stroke="currentColor"
              strokeWidth="1.2"
            />
          </svg>

          {/* Andaaz Se branding */}
          <div className="relative flex flex-col items-center text-center">
            <a
              href="#/"
              onClick={(e) => {
                if (onNavigateLanding) {
                  e.preventDefault();
                  onNavigateLanding();
                }
              }}
              className="group inline-flex flex-col items-center gap-2.5 rounded-2xl focus:outline-none focus-visible:ring-2 focus-visible:ring-[#A8D5BA]"
            >
              <div className="flex h-12 w-12 items-center justify-center rounded-2xl border border-[#BFE0CD]/35 bg-[#1B4234]/85 text-[#D8EFE0] shadow-inner transition-transform duration-200 group-hover:-translate-y-0.5">
                <Flame className="h-6 w-6" strokeWidth={1.85} aria-hidden="true" />
              </div>
              <div>
                <span className="font-serif text-2xl font-semibold tracking-tight text-[#F6FAF7]">
                  Andaaz Se
                </span>
                <p className="text-[11px] font-medium uppercase tracking-[0.22em] text-[#A8CBB6]">
                  Culinary Atelier
                </p>
              </div>
            </a>

            <h1
              id="login-heading"
              className="mt-5 font-serif text-3xl font-semibold tracking-tight text-[#F8FBF8]"
            >
              Welcome back
            </h1>
            <p className="mt-1.5 max-w-xs text-sm leading-relaxed text-[#CFE0D5]">
              Sign in to open your cooking videos, saved recipes, and personalized dish inspiration.
            </p>
          </div>

          <form onSubmit={handleFormSubmit} noValidate className="mt-7 space-y-4">
            {/* Email */}
            <div>
              <label
                htmlFor="login-email"
                className="block text-xs font-semibold uppercase tracking-[0.14em] text-[#C5DDD0]"
              >
                Email Address
              </label>
              <div className="relative mt-1.5">
                <Mail
                  className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[#9DC4AE]"
                  aria-hidden="true"
                />
                <input
                  id="login-email"
                  name="email"
                  type="email"
                  autoComplete="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="chef@example.com"
                  className="w-full rounded-xl border border-[#B9DAC6]/25 bg-[#0D211A]/65 py-2.5 pl-10 pr-4 text-sm text-[#F5F9F6] placeholder:text-[#8FB09E] focus:border-[#A4D4B7] focus:bg-[#0D211A]/85 focus:outline-none focus:ring-2 focus:ring-[#9FD0B3]/35"
                  required
                />
              </div>
            </div>

            {/* Password */}
            <div>
              <div className="flex items-center justify-between gap-2">
                <label
                  htmlFor="login-password"
                  className="block text-xs font-semibold uppercase tracking-[0.14em] text-[#C5DDD0]"
                >
                  Password
                </label>
                <a
                  href="#/forgot-password"
                  onClick={(e) => {
                    if (onNavigateForgotPassword) {
                      e.preventDefault();
                      onNavigateForgotPassword();
                    }
                  }}
                  className="text-xs font-medium text-[#AEE0C2] underline-offset-4 hover:text-white hover:underline focus:outline-none focus-visible:ring-2 focus-visible:ring-[#A8D5BA]"
                >
                  Forgot password?
                </a>
              </div>
              <div className="relative mt-1.5">
                <Lock
                  className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[#9DC4AE]"
                  aria-hidden="true"
                />
                <input
                  id="login-password"
                  name="password"
                  type={showPassword ? "text" : "password"}
                  autoComplete="current-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Enter your password"
                  className="w-full rounded-xl border border-[#B9DAC6]/25 bg-[#0D211A]/65 py-2.5 pl-10 pr-11 text-sm text-[#F5F9F6] placeholder:text-[#8FB09E] focus:border-[#A4D4B7] focus:bg-[#0D211A]/85 focus:outline-none focus:ring-2 focus:ring-[#9FD0B3]/35"
                  required
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((prev) => !prev)}
                  aria-label={showPassword ? "Hide password" : "Show password"}
                  aria-pressed={showPassword}
                  className="absolute right-2.5 top-1/2 inline-flex h-7 w-7 -translate-y-1/2 items-center justify-center rounded-lg text-[#B5D6C3] transition-colors hover:bg-white/10 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-[#A8D5BA]"
                >
                  {showPassword ? (
                    <EyeOff className="h-4 w-4" aria-hidden="true" />
                  ) : (
                    <Eye className="h-4 w-4" aria-hidden="true" />
                  )}
                </button>
              </div>
            </div>

            {/* Remember me */}
            <div className="flex items-center justify-between pt-0.5">
              <label
                htmlFor="login-remember"
                className="inline-flex cursor-pointer items-center gap-2.5 text-xs font-medium text-[#D5E6DC]"
              >
                <input
                  id="login-remember"
                  name="rememberMe"
                  type="checkbox"
                  checked={rememberMe}
                  onChange={(e) => setRememberMe(e.target.checked)}
                  className="h-4 w-4 rounded border-[#B9DAC6]/40 bg-[#0D211A]/80 text-[#3F8E65] focus:ring-2 focus:ring-[#9FD0B3]/45 focus:ring-offset-0"
                />
                <span>Remember me on this device</span>
              </label>
            </div>

            {/* Error, verification helper, or info banner */}
            {infoBanner && !activeError && !noticeMessage && (
              <div
                role="status"
                aria-live="polite"
                className="flex items-start gap-2.5 rounded-xl border border-[#A9D5BA]/35 bg-[#1B4234]/75 px-3.5 py-2.5 text-xs leading-relaxed text-[#E3F3E8]"
              >
                <Leaf className="mt-0.5 h-4 w-4 shrink-0 text-[#9FD0B3]" aria-hidden="true" />
                <span>{infoBanner}</span>
              </div>
            )}

            {activeError && (
              <div
                role="alert"
                className="space-y-1.5 rounded-xl border border-red-300/35 bg-red-950/60 px-3.5 py-2.5 text-xs leading-relaxed text-red-100"
              >
                <div className="flex items-start gap-2.5">
                  <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-300" aria-hidden="true" />
                  <span>{activeError}</span>
                </div>
                {unverifiedEmail && (
                  <a
                    href={`#/verify-email?state=pending&email=${encodeURIComponent(unverifiedEmail)}`}
                    onClick={(e) => {
                      if (onNavigateVerify) {
                        e.preventDefault();
                        onNavigateVerify(unverifiedEmail);
                      }
                    }}
                    className="inline-block pl-6 font-semibold text-[#B9EAD0] underline underline-offset-4 hover:text-white"
                  >
                    Open verification options &rarr;
                  </a>
                )}
              </div>
            )}

            {noticeMessage && !activeError && (
              <div
                role="status"
                aria-live="polite"
                className="flex items-start gap-2.5 rounded-xl border border-[#A9D5BA]/35 bg-[#1B4234]/75 px-3.5 py-2.5 text-xs leading-relaxed text-[#E3F3E8]"
              >
                <Leaf className="mt-0.5 h-4 w-4 shrink-0 text-[#9FD0B3]" aria-hidden="true" />
                <span>{noticeMessage}</span>
              </div>
            )}

            {/* Login button */}
            <button
              type="submit"
              disabled={isSubmitting}
              className="group inline-flex w-full items-center justify-center gap-2 rounded-full bg-gradient-to-r from-[#3D8B63] to-[#2F7350] px-6 py-3 text-sm font-semibold text-white shadow-[0_12px_28px_-10px_rgba(34,104,69,0.85)] transition-all duration-200 hover:-translate-y-0.5 hover:from-[#479C70] hover:to-[#35815B] focus:outline-none focus-visible:ring-2 focus-visible:ring-[#B6E2C7] focus-visible:ring-offset-2 focus-visible:ring-offset-[#112B22] disabled:cursor-not-allowed disabled:opacity-65"
            >
              {isSubmitting ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                  <span>Signing in...</span>
                </>
              ) : (
                <>
                  <span>Log In</span>
                  <ArrowRight
                    className="h-4 w-4 transition-transform duration-200 group-hover:translate-x-0.5"
                    aria-hidden="true"
                  />
                </>
              )}
            </button>
          </form>

          {/* Create account link */}
          <div className="mt-6 border-t border-[#CFE4D7]/15 pt-5 text-center text-xs text-[#C7DDD0]">
            <span>New to Andaaz Se? </span>
            <a
              href="#/register"
              onClick={(e) => {
                if (onNavigateRegister) {
                  e.preventDefault();
                  onNavigateRegister();
                }
              }}
              className="font-semibold text-[#B9EAD0] underline-offset-4 hover:text-white hover:underline focus:outline-none focus-visible:ring-2 focus-visible:ring-[#A8D5BA]"
            >
              Create an account
            </a>
          </div>
        </section>
      </div>

      {/* Subtle botanical footer note */}
      <footer className="relative z-10 px-4 pb-5 text-center text-[11px] text-[#AFC9B9]">
        Andaaz Se &mdash; Real cooking intelligence, crafted for your kitchen.
      </footer>
    </main>
  );
}
