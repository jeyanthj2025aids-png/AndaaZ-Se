import { useState } from "react";
import {
  AlertCircle,
  ArrowRight,
  CheckCircle2,
  Clock,
  Loader2,
  Mail,
  RefreshCw,
  ShieldAlert,
} from "lucide-react";
import { isValidEmail } from "../../utils/passwordStrength";

const STATE_CONFIG = {
  pending: {
    eyebrow: "Account Verification Pending",
    title: "Confirm your email address",
    description:
      "Your Andaaz Se account is waiting for email verification. Confirm your inbox link to activate private video uploads and saved preferences.",
    icon: Clock,
    iconWrap: "border-amber-300 bg-amber-50 text-status-warning",
  },
  sent: {
    eyebrow: "Verification Email Sent",
    title: "Check your inbox",
    description:
      "We sent a single-use verification link to your email address. Open the link inside that email to activate your Andaaz Se account.",
    icon: Mail,
    iconWrap: "border-accent/40 bg-accent-soft text-accent-dark",
  },
  verified: {
    eyebrow: "Email Verified",
    title: "Your account is verified",
    description:
      "Thank you for confirming your email ownership. You can now sign in to access your culinary studio and saved recipes.",
    icon: CheckCircle2,
    iconWrap: "border-emerald-300 bg-emerald-50 text-status-success",
  },
  invalid_or_expired: {
    eyebrow: "Verification Link Invalid",
    title: "Link expired or already used",
    description:
      "This verification link is invalid, malformed, or has expired. Request a new verification email below.",
    icon: ShieldAlert,
    iconWrap: "border-red-300 bg-red-50 text-status-error",
  },
  resend: {
    eyebrow: "Resend Verification",
    title: "Request a new verification link",
    description:
      "Enter the email address associated with your unverified Andaaz Se account to receive a fresh verification link.",
    icon: RefreshCw,
    iconWrap: "border-accent/40 bg-accent-soft text-accent-dark",
  },
};

export function EmailVerificationPage({
  initialState = "pending",
  email = "",
  token = "",
  isProcessing = false,
  serverError = "",
  statusBanner = "",
  onVerifyToken,
  onResendVerification,
  onNavigateLogin,
  onNavigateRegister,
}) {
  const [viewState, setViewState] = useState(initialState);
  const [resendEmail, setResendEmail] = useState(email);
  const [localError, setLocalError] = useState("");
  const [noticeMessage, setNoticeMessage] = useState(statusBanner);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const activeConfig = STATE_CONFIG[viewState] || STATE_CONFIG.pending;
  const Icon = activeConfig.icon;
  const activeError = serverError || localError;
  const busy = isProcessing || isSubmitting;

  const handleConfirmToken = async () => {
    setLocalError("");
    setNoticeMessage("");
    if (!token) {
      setViewState("invalid_or_expired");
      return;
    }
    if (typeof onVerifyToken === "function") {
      try {
        setIsSubmitting(true);
        await onVerifyToken(token);
        setViewState("verified");
      } catch (err) {
        setLocalError(
          err?.message || "Verification link is invalid or has expired."
        );
        setViewState("invalid_or_expired");
      } finally {
        setIsSubmitting(false);
      }
      return;
    }
    setNoticeMessage(
      "Email verification API integration will be connected in the next Phase 5 step. Verification was not simulated."
    );
  };

  const handleResendSubmit = async (event) => {
    event.preventDefault();
    setLocalError("");
    setNoticeMessage("");

    const trimmed = resendEmail.trim();
    if (!isValidEmail(trimmed)) {
      setLocalError("Enter a valid email address.");
      return;
    }

    if (typeof onResendVerification === "function") {
      try {
        setIsSubmitting(true);
        await onResendVerification(trimmed);
        setViewState("sent");
      } catch (err) {
        setLocalError(
          err?.message || "Unable to resend verification email right now."
        );
      } finally {
        setIsSubmitting(false);
      }
      return;
    }

    setNoticeMessage(
      "Verification email delivery will be connected once the backend auth routes are wired. No email was sent or simulated."
    );
  };

  const showResendForm =
    viewState === "pending" ||
    viewState === "sent" ||
    viewState === "invalid_or_expired" ||
    viewState === "resend";

  return (
    <main className="relative min-h-[calc(100vh-4.5rem)] overflow-hidden">
      <div
        aria-hidden="true"
        className="pointer-events-none fixed inset-0 z-0 bg-cover bg-center bg-no-repeat"
        style={{ backgroundImage: "url('/images/feature-prep.jpg')" }}
      />
      <div aria-hidden="true" className="ivory-scrim-studio pointer-events-none fixed inset-0 z-0" />

      <div className="relative z-10 mx-auto flex max-w-xl items-center justify-center px-4 py-12 sm:px-6 lg:py-16">
        <section
          aria-labelledby="verify-heading"
          className="w-full rounded-3xl border border-border bg-surface/95 p-6 text-ink shadow-editorial backdrop-blur-md sm:p-8"
        >
          <div className="flex items-start gap-4">
            <div
              className={`flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl border ${activeConfig.iconWrap}`}
              aria-hidden="true"
            >
              <Icon
                className={`h-5 w-5 ${
                  viewState === "verified" ? "atelier-tick-draw" : ""
                }`}
              />
            </div>
            <div>
              <p className="text-xs font-semibold uppercase tracking-[0.18em] text-accent-dark">
                {activeConfig.eyebrow}
              </p>
              <h1
                id="verify-heading"
                className="mt-1 font-serif text-2xl font-semibold text-ink sm:text-3xl"
              >
                {activeConfig.title}
              </h1>
            </div>
          </div>

          <p className="mt-4 text-sm leading-relaxed text-ink-muted">
            {activeConfig.description}
          </p>

          {email && viewState !== "verified" && (
            <div className="mt-4 rounded-2xl border border-border bg-canvas px-4 py-3 text-xs text-ink">
              <span className="font-semibold text-ink-muted">Account email: </span>
              <span className="font-semibold">{email}</span>
            </div>
          )}

          {token && viewState !== "verified" && (
            <div className="mt-5">
              <button
                type="button"
                disabled={busy}
                onClick={handleConfirmToken}
                className="atelier-btn-primary inline-flex w-full items-center justify-center gap-2 rounded-full bg-accent px-6 py-3 text-sm font-semibold text-surface hover:bg-accent-hover disabled:opacity-65"
              >
                {busy ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                    <span>Verifying Email...</span>
                  </>
                ) : (
                  <>
                    <span>Confirm Email Verification</span>
                    <ArrowRight className="h-4 w-4" aria-hidden="true" />
                  </>
                )}
              </button>
            </div>
          )}

          {activeError && (
            <div
              role="alert"
              className="mt-4 flex items-start gap-2.5 rounded-xl border border-red-300 bg-red-50 px-3.5 py-2.5 text-xs text-red-900"
            >
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-status-error" aria-hidden="true" />
              <span>{activeError}</span>
            </div>
          )}

          {noticeMessage && !activeError && (
            <div
              role="status"
              aria-live="polite"
              className="mt-4 flex items-start gap-2.5 rounded-xl border border-accent/35 bg-accent-soft px-3.5 py-2.5 text-xs text-espresso"
            >
              <Mail className="mt-0.5 h-4 w-4 shrink-0 text-accent-dark" aria-hidden="true" />
              <span>{noticeMessage}</span>
            </div>
          )}

          {showResendForm && (
            <form
              onSubmit={handleResendSubmit}
              noValidate
              className="mt-6 rounded-2xl border border-border bg-canvas/85 p-4"
            >
              <p className="text-xs font-semibold uppercase tracking-[0.14em] text-ink-muted">
                Resend Verification Email
              </p>
              <div className="mt-2.5 flex flex-col gap-2.5 sm:flex-row">
                <label htmlFor="verify-resend-email" className="sr-only">
                  Email address
                </label>
                <input
                  id="verify-resend-email"
                  name="resendEmail"
                  type="email"
                  autoComplete="email"
                  value={resendEmail}
                  onChange={(e) => setResendEmail(e.target.value)}
                  placeholder="Enter your account email"
                  className="min-w-0 flex-1 rounded-full border border-border bg-surface px-4 py-2 text-xs text-ink placeholder:text-ink-subtle focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/25"
                />
                <button
                  type="submit"
                  disabled={busy}
                  className="atelier-btn-secondary inline-flex shrink-0 items-center justify-center gap-1.5 rounded-full border border-border bg-surface px-4 py-2 text-xs font-semibold text-ink hover:border-accent disabled:opacity-65"
                >
                  <RefreshCw
                    className={`h-3.5 w-3.5 text-accent-dark ${
                      busy ? "animate-spin" : ""
                    }`}
                    aria-hidden="true"
                  />
                  <span>Resend Verification</span>
                </button>
              </div>
            </form>
          )}

          {viewState === "verified" && (
            <div className="mt-6">
              <a
                href="#/login"
                onClick={(e) => {
                  if (onNavigateLogin) {
                    e.preventDefault();
                    onNavigateLogin();
                  }
                }}
                className="atelier-btn-primary inline-flex w-full items-center justify-center gap-2 rounded-full bg-accent px-6 py-3 text-sm font-semibold text-surface hover:bg-accent-hover"
              >
                <span>Continue to Sign In</span>
                <ArrowRight className="h-4 w-4" aria-hidden="true" />
              </a>
            </div>
          )}

          <div className="mt-6 flex flex-wrap items-center justify-between gap-3 border-t border-border pt-5 text-xs text-ink-muted">
            <a
              href="#/login"
              onClick={(e) => {
                if (onNavigateLogin) {
                  e.preventDefault();
                  onNavigateLogin();
                }
              }}
              className="font-semibold text-accent-dark underline-offset-4 hover:underline"
            >
              Back to Sign In
            </a>
            <a
              href="#/register"
              onClick={(e) => {
                if (onNavigateRegister) {
                  e.preventDefault();
                  onNavigateRegister();
                }
              }}
              className="font-semibold text-ink hover:text-accent-dark"
            >
              Create a different account
            </a>
          </div>
        </section>
      </div>
    </main>
  );
}
