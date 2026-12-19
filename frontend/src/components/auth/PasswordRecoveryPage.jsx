import { useState } from "react";
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Eye,
  EyeOff,
  KeyRound,
  Loader2,
  Lock,
  Mail,
  ShieldAlert,
} from "lucide-react";
import {
  evaluatePasswordStrength,
  isValidEmail,
} from "../../utils/passwordStrength";
import { PasswordStrengthMeter } from "./PasswordStrengthMeter";

const RECOVERY_STATE_META = {
  forgot: {
    eyebrow: "Password Recovery",
    title: "Forgot your password?",
    description:
      "Enter the email address linked to your Andaaz Se account and we will send password reset instructions if an account exists.",
    icon: KeyRound,
    iconWrap: "border-accent/40 bg-accent-soft text-accent-dark",
  },
  sent: {
    eyebrow: "Reset Instructions Sent",
    title: "Check your email inbox",
    description:
      "If an Andaaz Se account matches that email address, a time-limited password reset link has been queued for delivery.",
    icon: Mail,
    iconWrap: "border-accent/40 bg-accent-soft text-accent-dark",
  },
  reset: {
    eyebrow: "Choose New Password",
    title: "Reset your password",
    description:
      "Create a fresh, strong password exclusively for Andaaz Se. Signing in again will revoke older active sessions.",
    icon: Lock,
    iconWrap: "border-accent/40 bg-accent-soft text-accent-dark",
  },
  success: {
    eyebrow: "Password Updated",
    title: "Password reset complete",
    description:
      "Your Andaaz Se password has been updated securely. You can now sign in with your new credentials.",
    icon: CheckCircle2,
    iconWrap: "border-emerald-300 bg-emerald-50 text-status-success",
  },
  invalid_or_expired: {
    eyebrow: "Reset Link Invalid",
    title: "Reset link expired or invalid",
    description:
      "This password reset link has expired, was already used, or is invalid. Request a fresh link to continue.",
    icon: ShieldAlert,
    iconWrap: "border-red-300 bg-red-50 text-status-error",
  },
};

export function PasswordRecoveryPage({
  initialState = "forgot",
  resetToken = "",
  isSubmitting: externalSubmitting = false,
  serverError = "",
  onRequestReset,
  onConfirmReset,
  onNavigateLogin,
  onNavigateForgotPassword,
}) {
  const [viewState, setViewState] = useState(initialState);
  const [email, setEmail] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showNewPassword, setShowNewPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const [localError, setLocalError] = useState("");
  const [noticeMessage, setNoticeMessage] = useState("");
  const [internalSubmitting, setInternalSubmitting] = useState(false);

  const meta = RECOVERY_STATE_META[viewState] || RECOVERY_STATE_META.forgot;
  const Icon = meta.icon;
  const isSubmitting = externalSubmitting || internalSubmitting;
  const activeError = serverError || localError;
  const passwordsMismatch =
    Boolean(confirmPassword) && newPassword !== confirmPassword;

  const handleForgotSubmit = async (event) => {
    event.preventDefault();
    setLocalError("");
    setNoticeMessage("");

    const trimmedEmail = email.trim();
    if (!isValidEmail(trimmedEmail)) {
      setLocalError("Enter a valid email address.");
      return;
    }

    if (typeof onRequestReset === "function") {
      try {
        setInternalSubmitting(true);
        await onRequestReset(trimmedEmail);
        setViewState("sent");
      } catch (err) {
        setLocalError(
          err?.message || "Unable to request password reset right now."
        );
      } finally {
        setInternalSubmitting(false);
      }
      return;
    }

    setNoticeMessage(
      "Password recovery API integration will be connected in the next Phase 5 step. No reset email was sent or simulated."
    );
  };

  const handleResetSubmit = async (event) => {
    event.preventDefault();
    setLocalError("");
    setNoticeMessage("");

    if (!resetToken) {
      setViewState("invalid_or_expired");
      return;
    }

    const strength = evaluatePasswordStrength(newPassword);
    if (!strength.checks.minLength) {
      setLocalError("Your new password must be at least 10 characters long.");
      return;
    }
    if (newPassword !== confirmPassword) {
      setLocalError("Passwords do not match.");
      return;
    }

    if (typeof onConfirmReset === "function") {
      try {
        setInternalSubmitting(true);
        await onConfirmReset({ token: resetToken, newPassword });
        setViewState("success");
      } catch (err) {
        setLocalError(
          err?.message || "Reset link is invalid or expired."
        );
        if (err?.status === 400 || err?.status === 410) {
          setViewState("invalid_or_expired");
        }
      } finally {
        setInternalSubmitting(false);
      }
      return;
    }

    setNoticeMessage(
      "Password reset API integration will be connected in the next Phase 5 step. Password was not updated or simulated."
    );
  };

  return (
    <main className="relative min-h-[calc(100vh-4.5rem)] overflow-hidden">
      <div
        aria-hidden="true"
        className="pointer-events-none fixed inset-0 z-0 bg-cover bg-center bg-no-repeat"
        style={{ backgroundImage: "url('/images/feature-tempering.jpg')" }}
      />
      <div aria-hidden="true" className="ivory-scrim-studio pointer-events-none fixed inset-0 z-0" />

      <div className="relative z-10 mx-auto flex max-w-xl items-center justify-center px-4 py-12 sm:px-6 lg:py-16">
        <section
          aria-labelledby="recovery-heading"
          className="w-full rounded-3xl border border-border bg-surface/95 p-6 text-ink shadow-editorial backdrop-blur-md sm:p-8"
        >
          <div className="flex items-start gap-4">
            <div
              className={`flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl border ${meta.iconWrap}`}
              aria-hidden="true"
            >
              <Icon
                className={`h-5 w-5 ${
                  viewState === "success" ? "atelier-tick-draw" : ""
                }`}
              />
            </div>
            <div>
              <p className="text-xs font-semibold uppercase tracking-[0.18em] text-accent-dark">
                {meta.eyebrow}
              </p>
              <h1
                id="recovery-heading"
                className="mt-1 font-serif text-2xl font-semibold text-ink sm:text-3xl"
              >
                {meta.title}
              </h1>
            </div>
          </div>

          <p className="mt-4 text-sm leading-relaxed text-ink-muted">
            {meta.description}
          </p>

          {viewState === "forgot" && (
            <form onSubmit={handleForgotSubmit} noValidate className="mt-6 space-y-4">
              <div>
                <label
                  htmlFor="recovery-email"
                  className="block text-xs font-semibold uppercase tracking-[0.14em] text-ink-muted"
                >
                  Account Email Address
                </label>
                <div className="relative mt-1.5">
                  <Mail
                    className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-accent-dark"
                    aria-hidden="true"
                  />
                  <input
                    id="recovery-email"
                    name="email"
                    type="email"
                    autoComplete="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="you@example.com"
                    className="w-full rounded-xl border border-border bg-canvas py-2.5 pl-10 pr-4 text-sm text-ink placeholder:text-ink-subtle focus:border-accent focus:bg-surface focus:outline-none focus:ring-2 focus:ring-accent/25"
                    required
                  />
                </div>
              </div>

              {activeError && (
                <div
                  role="alert"
                  className="flex items-start gap-2.5 rounded-xl border border-red-300 bg-red-50 px-3.5 py-2.5 text-xs text-red-900"
                >
                  <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-status-error" aria-hidden="true" />
                  <span>{activeError}</span>
                </div>
              )}

              {noticeMessage && !activeError && (
                <div
                  role="status"
                  aria-live="polite"
                  className="flex items-start gap-2.5 rounded-xl border border-accent/35 bg-accent-soft px-3.5 py-2.5 text-xs text-espresso"
                >
                  <Mail className="mt-0.5 h-4 w-4 shrink-0 text-accent-dark" aria-hidden="true" />
                  <span>{noticeMessage}</span>
                </div>
              )}

              <button
                type="submit"
                disabled={isSubmitting}
                className="atelier-btn-primary inline-flex w-full items-center justify-center gap-2 rounded-full bg-accent px-6 py-3 text-sm font-semibold text-surface hover:bg-accent-hover disabled:opacity-65"
              >
                {isSubmitting ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                    <span>Sending Reset Link...</span>
                  </>
                ) : (
                  <>
                    <span>Send Reset Link</span>
                    <ArrowRight className="h-4 w-4" aria-hidden="true" />
                  </>
                )}
              </button>
            </form>
          )}

          {viewState === "sent" && (
            <div className="mt-6 space-y-4">
              {email && (
                <div className="rounded-2xl border border-border bg-canvas px-4 py-3 text-xs text-ink">
                  <span className="font-semibold text-ink-muted">Requested for: </span>
                  <span className="font-semibold">{email}</span>
                </div>
              )}
              <button
                type="button"
                onClick={() => setViewState("forgot")}
                className="atelier-btn-secondary inline-flex w-full items-center justify-center gap-2 rounded-full border border-border bg-canvas px-5 py-2.5 text-xs font-semibold text-ink hover:border-accent"
              >
                <span>Try a different email address</span>
              </button>
            </div>
          )}

          {viewState === "reset" && (
            <form onSubmit={handleResetSubmit} noValidate className="mt-6 space-y-4">
              <div>
                <label
                  htmlFor="recovery-new-password"
                  className="block text-xs font-semibold uppercase tracking-[0.14em] text-ink-muted"
                >
                  New Password
                </label>
                <div className="relative mt-1.5">
                  <Lock
                    className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-accent-dark"
                    aria-hidden="true"
                  />
                  <input
                    id="recovery-new-password"
                    name="newPassword"
                    type={showNewPassword ? "text" : "password"}
                    autoComplete="new-password"
                    value={newPassword}
                    onChange={(e) => setNewPassword(e.target.value)}
                    placeholder="At least 10 characters"
                    className="w-full rounded-xl border border-border bg-canvas py-2.5 pl-10 pr-11 text-sm text-ink placeholder:text-ink-subtle focus:border-accent focus:bg-surface focus:outline-none focus:ring-2 focus:ring-accent/25"
                    required
                  />
                  <button
                    type="button"
                    onClick={() => setShowNewPassword((prev) => !prev)}
                    aria-label={showNewPassword ? "Hide password" : "Show password"}
                    aria-pressed={showNewPassword}
                    className="absolute right-2.5 top-1/2 inline-flex h-7 w-7 -translate-y-1/2 items-center justify-center rounded-lg text-ink-muted hover:bg-surface-muted hover:text-ink"
                  >
                    {showNewPassword ? (
                      <EyeOff className="h-4 w-4" aria-hidden="true" />
                    ) : (
                      <Eye className="h-4 w-4" aria-hidden="true" />
                    )}
                  </button>
                </div>
                <PasswordStrengthMeter
                  id="recovery-password-strength"
                  password={newPassword}
                />
              </div>

              <div>
                <label
                  htmlFor="recovery-confirm-password"
                  className="block text-xs font-semibold uppercase tracking-[0.14em] text-ink-muted"
                >
                  Confirm New Password
                </label>
                <div className="relative mt-1.5">
                  <Lock
                    className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-accent-dark"
                    aria-hidden="true"
                  />
                  <input
                    id="recovery-confirm-password"
                    name="confirmPassword"
                    type={showConfirmPassword ? "text" : "password"}
                    autoComplete="new-password"
                    value={confirmPassword}
                    onChange={(e) => setConfirmPassword(e.target.value)}
                    placeholder="Re-enter your new password"
                    className={`w-full rounded-xl border bg-canvas py-2.5 pl-10 pr-11 text-sm text-ink placeholder:text-ink-subtle focus:bg-surface focus:outline-none focus:ring-2 ${
                      passwordsMismatch
                        ? "border-status-error focus:border-status-error focus:ring-status-error/25"
                        : "border-border focus:border-accent focus:ring-accent/25"
                    }`}
                    required
                  />
                  <button
                    type="button"
                    onClick={() => setShowConfirmPassword((prev) => !prev)}
                    aria-label={
                      showConfirmPassword
                        ? "Hide confirm password"
                        : "Show confirm password"
                    }
                    aria-pressed={showConfirmPassword}
                    className="absolute right-2.5 top-1/2 inline-flex h-7 w-7 -translate-y-1/2 items-center justify-center rounded-lg text-ink-muted hover:bg-surface-muted hover:text-ink"
                  >
                    {showConfirmPassword ? (
                      <EyeOff className="h-4 w-4" aria-hidden="true" />
                    ) : (
                      <Eye className="h-4 w-4" aria-hidden="true" />
                    )}
                  </button>
                </div>
                {passwordsMismatch && (
                  <p className="mt-1.5 text-xs font-medium text-status-error">
                    Passwords do not match.
                  </p>
                )}
              </div>

              {activeError && (
                <div
                  role="alert"
                  className="flex items-start gap-2.5 rounded-xl border border-red-300 bg-red-50 px-3.5 py-2.5 text-xs text-red-900"
                >
                  <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-status-error" aria-hidden="true" />
                  <span>{activeError}</span>
                </div>
              )}

              {noticeMessage && !activeError && (
                <div
                  role="status"
                  aria-live="polite"
                  className="flex items-start gap-2.5 rounded-xl border border-accent/35 bg-accent-soft px-3.5 py-2.5 text-xs text-espresso"
                >
                  <Lock className="mt-0.5 h-4 w-4 shrink-0 text-accent-dark" aria-hidden="true" />
                  <span>{noticeMessage}</span>
                </div>
              )}

              <button
                type="submit"
                disabled={isSubmitting}
                className="atelier-btn-primary inline-flex w-full items-center justify-center gap-2 rounded-full bg-accent px-6 py-3 text-sm font-semibold text-surface hover:bg-accent-hover disabled:opacity-65"
              >
                {isSubmitting ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                    <span>Updating Password...</span>
                  </>
                ) : (
                  <>
                    <span>Reset Password</span>
                    <ArrowRight className="h-4 w-4" aria-hidden="true" />
                  </>
                )}
              </button>
            </form>
          )}

          {viewState === "success" && (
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

          {viewState === "invalid_or_expired" && (
            <div className="mt-6">
              <a
                href="#/forgot-password"
                onClick={(e) => {
                  if (onNavigateForgotPassword) {
                    e.preventDefault();
                    onNavigateForgotPassword();
                  } else {
                    e.preventDefault();
                    setViewState("forgot");
                  }
                }}
                className="atelier-btn-primary inline-flex w-full items-center justify-center gap-2 rounded-full bg-accent px-6 py-3 text-sm font-semibold text-surface hover:bg-accent-hover"
              >
                <span>Request a New Reset Link</span>
                <ArrowRight className="h-4 w-4" aria-hidden="true" />
              </a>
            </div>
          )}

          <div className="mt-6 border-t border-border pt-5">
            <a
              href="#/login"
              onClick={(e) => {
                if (onNavigateLogin) {
                  e.preventDefault();
                  onNavigateLogin();
                }
              }}
              className="inline-flex items-center gap-1.5 text-xs font-semibold text-accent-dark underline-offset-4 hover:underline"
            >
              <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Back to Sign In</span>
            </a>
          </div>
        </section>
      </div>
    </main>
  );
}
