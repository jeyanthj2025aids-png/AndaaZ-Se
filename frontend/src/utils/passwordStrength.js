const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export function isValidEmail(value) {
  return EMAIL_PATTERN.test((value || "").trim());
}

export function evaluatePasswordStrength(password = "") {
  const value = String(password || "");
  const checks = {
    minLength: value.length >= 10,
    hasUpper: /[A-Z]/.test(value),
    hasLower: /[a-z]/.test(value),
    hasNumber: /\d/.test(value),
    hasSymbol: /[^A-Za-z0-9]/.test(value),
  };

  if (!value) {
    return {
      score: 0,
      label: "Not set",
      barPercent: 0,
      checks,
    };
  }

  let passed = Object.values(checks).filter(Boolean).length;
  if (value.length < 8) {
    passed = Math.min(passed, 1);
  }

  let label = "Weak";
  if (passed >= 5) {
    label = "Strong";
  } else if (passed === 4) {
    label = "Good";
  } else if (passed >= 2 && value.length >= 8) {
    label = "Fair";
  }

  return {
    score: passed,
    label,
    barPercent: Math.round((passed / 5) * 100),
    checks,
  };
}
