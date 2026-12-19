import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import { EmailVerificationPage } from "../components/auth/EmailVerificationPage";
import { LoginPage } from "../components/auth/LoginPage";
import { PasswordRecoveryPage } from "../components/auth/PasswordRecoveryPage";
import { RegisterPage } from "../components/auth/RegisterPage";

describe("Phase 5 Authentication UI/UX components and routing", () => {
  beforeEach(() => {
    window.location.hash = "";
    vi.spyOn(window, "scrollTo").mockImplementation(() => {});
  });

  afterEach(() => {
    window.location.hash = "";
    vi.restoreAllMocks();
  });

  it("renders botanical LoginPage with all required controls, validation, show/hide toggle, and no fake login", async () => {
    const onSubmit = vi.fn().mockResolvedValue(undefined);
    const { rerender } = render(<LoginPage />);

    expect(screen.getByText("Andaaz Se")).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: /welcome back/i })
    ).toBeInTheDocument();
    expect(screen.getByLabelText(/email address/i)).toBeInTheDocument();
    const passwordInput = screen.getByLabelText(/^password$/i);
    expect(passwordInput).toHaveAttribute("type", "password");

    const toggleBtn = screen.getByRole("button", { name: /show password/i });
    fireEvent.click(toggleBtn);
    expect(passwordInput).toHaveAttribute("type", "text");
    expect(
      screen.getByRole("button", { name: /hide password/i })
    ).toHaveAttribute("aria-pressed", "true");

    expect(
      screen.getByLabelText(/remember me on this device/i)
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: /forgot password\?/i })
    ).toHaveAttribute("href", "#/forgot-password");
    expect(
      screen.getByRole("link", { name: /create an account/i })
    ).toHaveAttribute("href", "#/register");

    // Validation error on invalid email
    fireEvent.change(screen.getByLabelText(/email address/i), {
      target: { value: "invalid-email" },
    });
    fireEvent.click(screen.getByRole("button", { name: /log in/i }));
    expect(screen.getByRole("alert")).toHaveTextContent(
      /valid email address/i
    );

    // Without API handler, shows honest notice (no fake success)
    fireEvent.change(screen.getByLabelText(/email address/i), {
      target: { value: "chef@andaaz.test" },
    });
    fireEvent.change(passwordInput, { target: { value: "MyCookingPass!1" } });
    fireEvent.click(screen.getByRole("button", { name: /log in/i }));
    expect(screen.getByRole("status")).toHaveTextContent(
      /not transmitted or simulated/i
    );

    // With wired handler, forwards email, password, rememberMe (defaults true; click toggles false)
    rerender(<LoginPage onSubmit={onSubmit} />);
    expect(screen.getByLabelText(/remember me on this device/i)).toBeChecked();
    fireEvent.click(screen.getByLabelText(/remember me on this device/i));
    fireEvent.click(screen.getByRole("button", { name: /log in/i }));

    await waitFor(() => {
      expect(onSubmit).toHaveBeenCalledWith({
        email: "chef@andaaz.test",
        password: "MyCookingPass!1",
        rememberMe: false,
      });
    });
  });

  it("renders RegisterPage with strength meter, password match validation, terms checkbox, and honest submit", async () => {
    const onSubmit = vi.fn().mockResolvedValue(undefined);
    render(<RegisterPage onSubmit={onSubmit} />);

    expect(
      screen.getByRole("heading", { name: /join andaaz se/i })
    ).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(/full name/i), {
      target: { value: "Meera Nair" },
    });
    fireEvent.change(screen.getByLabelText(/email address/i), {
      target: { value: "meera@example.com" },
    });

    const pwd = screen.getByLabelText(/andaaz se password/i);
    const confirm = screen.getByLabelText(/^confirm password$/i);

    fireEvent.change(pwd, { target: { value: "abc" } });
    expect(screen.getByText("Weak")).toBeInTheDocument();

    fireEvent.change(pwd, { target: { value: "CulinaryChef!2026" } });
    expect(screen.getByText("Strong")).toBeInTheDocument();

    fireEvent.change(confirm, { target: { value: "DifferentPass1" } });
    expect(screen.getByText("Passwords do not match.")).toBeInTheDocument();

    fireEvent.change(confirm, { target: { value: "CulinaryChef!2026" } });
    fireEvent.click(screen.getByRole("button", { name: /create account/i }));
    expect(screen.getByRole("alert")).toHaveTextContent(/terms and conditions/i);

    fireEvent.click(screen.getByLabelText(/i accept the andaaz se/i));
    fireEvent.click(screen.getByRole("button", { name: /create account/i }));

    await waitFor(() => {
      expect(onSubmit).toHaveBeenCalledWith({
        fullName: "Meera Nair",
        email: "meera@example.com",
        password: "CulinaryChef!2026",
        acceptedTerms: true,
      });
    });
  });

  it("renders all five EmailVerificationPage states cleanly", async () => {
    const onVerifyToken = vi.fn().mockResolvedValue(undefined);
    const onResendVerification = vi.fn().mockResolvedValue(undefined);

    const { rerender } = render(
      <EmailVerificationPage
        initialState="pending"
        email="chef@example.com"
        token="tok-123"
        onVerifyToken={onVerifyToken}
        onResendVerification={onResendVerification}
      />
    );
    expect(
      screen.getByRole("heading", { name: /confirm your email address/i })
    ).toBeInTheDocument();
    expect(screen.getByText("chef@example.com")).toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("button", { name: /confirm email verification/i })
    );
    await waitFor(() => {
      expect(onVerifyToken).toHaveBeenCalledWith("tok-123");
      expect(
        screen.getByRole("heading", { name: /your account is verified/i })
      ).toBeInTheDocument();
    });

    rerender(<EmailVerificationPage key="sent" initialState="sent" />);
    expect(
      screen.getByRole("heading", { name: /check your inbox/i })
    ).toBeInTheDocument();

    rerender(
      <EmailVerificationPage
        key="invalid_or_expired"
        initialState="invalid_or_expired"
      />
    );
    expect(
      screen.getByRole("heading", { name: /link expired or already used/i })
    ).toBeInTheDocument();

    rerender(
      <EmailVerificationPage
        key="resend"
        initialState="resend"
        onResendVerification={onResendVerification}
      />
    );
    expect(
      screen.getByRole("heading", { name: /request a new verification link/i })
    ).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText(/^email address$/i), {
      target: { value: "chef@example.com" },
    });
    fireEvent.click(
      screen.getByRole("button", { name: /resend verification/i })
    );
    await waitFor(() => {
      expect(onResendVerification).toHaveBeenCalledWith("chef@example.com");
      expect(
        screen.getByRole("heading", { name: /check your inbox/i })
      ).toBeInTheDocument();
    });
  });

  it("renders all five PasswordRecoveryPage states cleanly", async () => {
    const onRequestReset = vi.fn().mockResolvedValue(undefined);
    const onConfirmReset = vi.fn().mockResolvedValue(undefined);

    const { rerender } = render(
      <PasswordRecoveryPage
        initialState="forgot"
        onRequestReset={onRequestReset}
      />
    );
    expect(
      screen.getByRole("heading", { name: /forgot your password\?/i })
    ).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(/account email address/i), {
      target: { value: "chef@example.com" },
    });
    fireEvent.click(screen.getByRole("button", { name: /send reset link/i }));
    await waitFor(() => {
      expect(onRequestReset).toHaveBeenCalledWith("chef@example.com");
      expect(
        screen.getByRole("heading", { name: /check your email inbox/i })
      ).toBeInTheDocument();
    });

    rerender(
      <PasswordRecoveryPage
        key="reset"
        initialState="reset"
        resetToken="reset-tok-1"
        onConfirmReset={onConfirmReset}
      />
    );
    expect(
      screen.getByRole("heading", { name: /reset your password/i })
    ).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText(/^new password$/i), {
      target: { value: "FreshAtelier!2026" },
    });
    fireEvent.change(screen.getByLabelText(/^confirm new password$/i), {
      target: { value: "FreshAtelier!2026" },
    });
    fireEvent.click(screen.getByRole("button", { name: /reset password/i }));
    await waitFor(() => {
      expect(onConfirmReset).toHaveBeenCalledWith({
        token: "reset-tok-1",
        newPassword: "FreshAtelier!2026",
      });
      expect(
        screen.getByRole("heading", { name: /password reset complete/i })
      ).toBeInTheDocument();
    });

    rerender(
      <PasswordRecoveryPage
        key="invalid_or_expired"
        initialState="invalid_or_expired"
      />
    );
    expect(
      screen.getByRole("heading", { name: /reset link expired or invalid/i })
    ).toBeInTheDocument();
  });

  it("navigates across authentication hash routes in App without breaking existing routes", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({ status: "healthy" }),
      })
    );

    render(<App />);

    // Open Login from Header Sign In
    fireEvent.click(screen.getByRole("link", { name: /sign in/i }));
    expect(window.location.hash).toBe("#/login");
    expect(
      screen.getByRole("heading", { name: /welcome back/i })
    ).toBeInTheDocument();

    // Navigate to Register from Login
    fireEvent.click(screen.getByRole("link", { name: /create an account/i }));
    expect(window.location.hash).toBe("#/register");
    expect(
      screen.getByRole("heading", { name: /join andaaz se/i })
    ).toBeInTheDocument();

    // Navigate directly to verification and reset states via hashchange
    window.location.hash = "#/verify-email?state=verified";
    fireEvent(window, new HashChangeEvent("hashchange"));
    await waitFor(() => {
      expect(
        screen.getByRole("heading", { name: /your account is verified/i })
      ).toBeInTheDocument();
    });

    window.location.hash = "#/reset-password?state=invalid_or_expired";
    fireEvent(window, new HashChangeEvent("hashchange"));
    await waitFor(() => {
      expect(
        screen.getByRole("heading", { name: /reset link expired or invalid/i })
      ).toBeInTheDocument();
    });
  });
});
