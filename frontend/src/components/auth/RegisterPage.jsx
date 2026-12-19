import { useState } from "react";
import {
  AlertCircle,
  ArrowRight,
  Eye,
  EyeOff,
  Flame,
  Loader2,
  Lock,
  Mail,
  ShieldCheck,
  User,
} from "lucide-react";
import {
  evaluatePasswordStrength,
  isValidEmail,
} from "../../utils/passwordStrength";
import { PasswordStrengthMeter } from "./PasswordStrengthMeter";

export function RegisterPage({
  onSubmit,
  onNavigateLogin,
  isSubmitting: externalSubmitting = false,
  serverError = "",
}) {
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const [acceptedTerms, setAcceptedTerms] = useState(false);
  const [validationError, setValidationError] = useState("");
  const [noticeMessage, setNoticeMessage] = useState("");
  const [internalSubmitting, setInternalSubmitting] = useState(false);

  const isSubmitting = externalSubmitting || internalSubmitting;
  const activeError = serverError || validationError;
  const passwordsMismatch =
    Boolean(confirmPassword) && password !== confirmPassword;

  const handleFormSubmit = async (event) => {
    event.preventDefault();
    setValidationError("");
    setNoticeMessage("");

    const cleanedName = fullName.trim();
    const cleanedEmail = email.trim();
    const strength = evaluatePasswordStrength(password);

    if (cleanedName.length < 2) {
      setValidationError("Enter your full name (at least 2 characters).");
      return;
    }
    if (!isValidEmail(cleanedEmail)) {
      setValidationError("Enter a valid email address.");
      return;
    }
    if (!strength.checks.minLength) {
      setValidationError(
        "Create an Andaaz Se password that is at least 10 characters long."
      );
      return;
    }
    if (password !== confirmPassword) {
      setValidationError("Passwords do not match.");
      return;
    }
    if (!acceptedTerms) {
      setValidationError(
        "Please accept the Terms and Conditions to create your account."
      );
      return;
    }

    if (typeof onSubmit === "function") {
      try {
        setInternalSubmitting(true);
        await onSubmit({
          fullName: cleanedName,
          email: cleanedEmail,
          password,
          acceptedTerms,
        });
      } catch (err) {
        setValidationError(
          err?.message || "Unable to create your account right now."
        );
      } finally {
        setInternalSubmitting(false);
      }
      return;
    }

    setNoticeMessage(
      "Account registration API integration will be connected in the next Phase 5 step. No account was created or simulated."
    );
  };

  return (
    <main className="relative min-h-[calc(100vh-4.5rem)] overflow-hidden">
      {/* Subtle culinary photography backdrop matching existing Andaaz Se pages */}
      <div
        aria-hidden="true"
        className="pointer-events-none fixed inset-0 z-0 bg-cover bg-center bg-no-repeat"
        style={{ backgroundImage: "url('/images/hero-culinary.jpg')" }}
      />
      <div aria-hidden="true" className="ivory-scrim-studio pointer-events-none fixed inset-0 z-0" />

      <div className="relative z-10 mx-auto grid max-w-5xl items-start gap-8 px-4 py-10 sm:px-6 lg:grid-cols-12 lg:gap-10 lg:px-8 lg:py-14">
        {/* Left Dark Forest Atelier Context Card */}
        <aside className="rounded-3xl border border-gold/25 bg-forest/95 p-7 text-canvas shadow-editorial backdrop-blur-md lg:col-span-5 lg:p-8">
          <div className="inline-flex items-center gap-2 rounded-full border border-gold/30 bg-forest-surface px-3 py-1 text-[11px] font-semibold uppercase tracking-[0.18em] text-gold">
            <Flame className="h-3.5 w-3.5 text-accent" aria-hidden="true" />
            <span>Culinary Atelier Account</span>
          </div>

          <h1 className="mt-5 font-serif text-3xl font-semibold leading-tight text-canvas sm:text-4xl">
            Build your private kitchen archive.
          </h1>
          <p className="mt-3 text-sm leading-relaxed text-champagne">
            Keep your cooking video analyses, multilingual recipes, dietary exclusions, and personalized recommendations isolated to your personal account.
          </p>

          <ul className="mt-6 space-y-3 border-t border-gold/20 pt-5 text-xs leading-relaxed text-champagne">
            <li className="flex items-start gap-2.5">
              <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-accent" aria-hidden="true" />
              <span>
                Create a dedicated password exclusively for Andaaz Se &mdash; never enter your Gmail or email provider password.
              </span>
            </li>
            <li className="flex items-start gap-2.5">
              <Mail className="mt-0.5 h-4 w-4 shrink-0 text-accent" aria-hidden="true" />
              <span>
                Email verification confirms ownership before your private video studio and saved preferences activate.
              </span>
            </li>
          </ul>
        </aside>

        {/* Right Warm Ivory Registration Form Card */}
        <section
          aria-labelledby="register-heading"
          className="rounded-3xl border border-border bg-surface/95 p-6 text-ink shadow-editorial backdrop-blur-md sm:p-8 lg:col-span-7"
        >
          <p className="text-xs font-semibold uppercase tracking-[0.18em] text-accent-dark">
            Create Account
          </p>
          <h2
            id="register-heading"
            className="mt-1 font-serif text-2xl font-semibold text-ink sm:text-3xl"
          >
            Join Andaaz Se
          </h2>
          <p className="mt-1.5 text-sm text-ink-muted">
            Fill in your details below to register with an application-specific password.
          </p>

          <form onSubmit={handleFormSubmit} noValidate className="mt-6 space-y-4">
            {/* Full name */}
            <div>
              <label
                htmlFor="register-name"
                className="block text-xs font-semibold uppercase tracking-[0.14em] text-ink-muted"
              >
                Full Name
              </label>
              <div className="relative mt-1.5">
                <User
                  className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-accent-dark"
                  aria-hidden="true"
                />
                <input
                  id="register-name"
                  name="fullName"
                  type="text"
                  autoComplete="name"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Aarav Sharma"
                  className="w-full rounded-xl border border-border bg-canvas py-2.5 pl-10 pr-4 text-sm text-ink placeholder:text-ink-subtle focus:border-accent focus:bg-surface focus:outline-none focus:ring-2 focus:ring-accent/25"
                  required
                />
              </div>
            </div>

            {/* Email address */}
            <div>
              <label
                htmlFor="register-email"
                className="block text-xs font-semibold uppercase tracking-[0.14em] text-ink-muted"
              >
                Email Address
              </label>
              <div className="relative mt-1.5">
                <Mail
                  className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-accent-dark"
                  aria-hidden="true"
                />
                <input
                  id="register-email"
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

            {/* Password + Strength */}
            <div>
              <label
                htmlFor="register-password"
                className="block text-xs font-semibold uppercase tracking-[0.14em] text-ink-muted"
              >
                Andaaz Se Password
              </label>
              <div className="relative mt-1.5">
                <Lock
                  className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-accent-dark"
                  aria-hidden="true"
                />
                <input
                  id="register-password"
                  name="password"
                  type={showPassword ? "text" : "password"}
                  autoComplete="new-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  aria-describedby="register-password-strength"
                  placeholder="At least 10 characters"
                  className="w-full rounded-xl border border-border bg-canvas py-2.5 pl-10 pr-11 text-sm text-ink placeholder:text-ink-subtle focus:border-accent focus:bg-surface focus:outline-none focus:ring-2 focus:ring-accent/25"
                  required
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((prev) => !prev)}
                  aria-label={showPassword ? "Hide password" : "Show password"}
                  aria-pressed={showPassword}
                  className="absolute right-2.5 top-1/2 inline-flex h-7 w-7 -translate-y-1/2 items-center justify-center rounded-lg text-ink-muted hover:bg-surface-muted hover:text-ink focus:outline-none focus-visible:ring-2 focus-visible:ring-accent"
                >
                  {showPassword ? (
                    <EyeOff className="h-4 w-4" aria-hidden="true" />
                  ) : (
                    <Eye className="h-4 w-4" aria-hidden="true" />
                  )}
                </button>
              </div>
              <PasswordStrengthMeter
                id="register-password-strength"
                password={password}
              />
            </div>

            {/* Confirm Password */}
            <div>
              <label
                htmlFor="register-confirm-password"
                className="block text-xs font-semibold uppercase tracking-[0.14em] text-ink-muted"
              >
                Confirm Password
              </label>
              <div className="relative mt-1.5">
                <Lock
                  className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-accent-dark"
                  aria-hidden="true"
                />
                <input
                  id="register-confirm-password"
                  name="confirmPassword"
                  type={showConfirmPassword ? "text" : "password"}
                  autoComplete="new-password"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  placeholder="Re-enter your password"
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
                  className="absolute right-2.5 top-1/2 inline-flex h-7 w-7 -translate-y-1/2 items-center justify-center rounded-lg text-ink-muted hover:bg-surface-muted hover:text-ink focus:outline-none focus-visible:ring-2 focus-visible:ring-accent"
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

            {/* Terms & Conditions acceptance */}
            <div className="rounded-xl border border-border bg-canvas/70 px-3.5 py-3">
              <label
                htmlFor="register-terms"
                className="flex cursor-pointer items-start gap-2.5 text-xs leading-relaxed text-ink-muted"
              >
                <input
                  id="register-terms"
                  name="acceptedTerms"
                  type="checkbox"
                  checked={acceptedTerms}
                  onChange={(e) => setAcceptedTerms(e.target.checked)}
                  className="mt-0.5 h-4 w-4 shrink-0 rounded border-border text-accent focus:ring-2 focus:ring-accent/35"
                  required
                />
                <span>
                  I accept the Andaaz Se{" "}
                  <span className="font-semibold text-ink">
                    Terms &amp; Conditions
                  </span>{" "}
                  and acknowledge that uploaded cooking videos and generated recipes are stored privately for my account.
                </span>
              </label>
            </div>

            {/* Error or honest notice */}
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
                <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-accent-dark" aria-hidden="true" />
                <span>{noticeMessage}</span>
              </div>
            )}

            {/* Create account submit */}
            <button
              type="submit"
              disabled={isSubmitting}
              className="atelier-btn-primary group inline-flex w-full items-center justify-center gap-2 rounded-full bg-accent px-6 py-3 text-sm font-semibold text-surface hover:bg-accent-hover focus:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-65"
            >
              {isSubmitting ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                  <span>Creating Account...</span>
                </>
              ) : (
                <>
                  <span>Create Account</span>
                  <ArrowRight
                    className="atelier-icon h-4 w-4 group-hover:translate-x-0.5"
                    aria-hidden="true"
                  />
                </>
              )}
            </button>
          </form>

          <div className="mt-6 border-t border-border pt-5 text-center text-xs text-ink-muted">
            <span>Already have an Andaaz Se account? </span>
            <a
              href="#/login"
              onClick={(e) => {
                if (onNavigateLogin) {
                  e.preventDefault();
                  onNavigateLogin();
                }
              }}
              className="font-semibold text-accent-dark underline-offset-4 hover:underline focus:outline-none focus-visible:ring-2 focus-visible:ring-accent"
            >
              Sign in here
            </a>
          </div>
        </section>
      </div>
    </main>
  );
}
