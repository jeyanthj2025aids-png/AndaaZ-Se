/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      colors: {
        forest: "#172B25",
        "forest-surface": "#20372F",
        "forest-secondary": "#20372F",
        canvas: "#F7F3EA",
        surface: "#FCF9F2",
        "surface-muted": "#EDE3D2",
        champagne: "#E7D9C3",
        ink: "#202722",
        espresso: "#29231F",
        "ink-muted": "#5C5950",
        "ink-subtle": "#6B675D",
        border: "#DDD0BA",
        accent: "#C47745",
        "accent-hover": "#AD6233",
        "accent-dark": "#965025",
        "accent-soft": "#F4E5D7",
        gold: "#C8A46B",
        copper: "#C47745",
        "copper-hover": "#AD6233",
        bronze: "#D6A66F",
        ivory: "#F7F3EA",
        "ivory-secondary": "#E7D9C3",
        "olive-border": "#DDD0BA",
        "status-success": "#2E6F4E",
        "status-warning": "#B56A24",
        "status-error": "#B83B30",
      },
      fontFamily: {
        sans: [
          "Plus Jakarta Sans",
          "Inter",
          "system-ui",
          "-apple-system",
          "Segoe UI",
          "Roboto",
          "sans-serif",
        ],
        serif: [
          "Playfair Display",
          "Georgia",
          "Cambria",
          "Times New Roman",
          "serif",
        ],
      },
      boxShadow: {
        editorial:
          "0 1px 3px rgba(23, 43, 37, 0.05), 0 14px 32px -16px rgba(23, 43, 37, 0.14)",
        "editorial-hover":
          "0 6px 16px rgba(23, 43, 37, 0.08), 0 22px 42px -16px rgba(23, 43, 37, 0.2)",
        "copper-selected":
          "0 16px 34px -12px rgba(23, 43, 37, 0.35), 0 0 0 2px #C47745",
      },
      keyframes: {
        "fade-up": {
          "0%": { opacity: "0", transform: "translateY(12px)" },
          "100%": { opacity: "1", transform: "translateY(0)" },
        },
        "fade-in": {
          "0%": { opacity: "0" },
          "100%": { opacity: "1" },
        },
        "page-enter": {
          "0%": {
            opacity: "0",
            transform: "translateY(14px)",
          },
          "100%": {
            opacity: "1",
            transform: "translateY(0)",
          },
        },
        "card-stagger": {
          "0%": {
            opacity: "0",
            transform: "translateY(10px)",
          },
          "100%": {
            opacity: "1",
            transform: "translateY(0)",
          },
        },
        "badge-pop": {
          "0%": { opacity: "0", transform: "scale(0.9)" },
          "100%": { opacity: "1", transform: "scale(1)" },
        },
        "shimmer-beam": {
          "0%": { transform: "translateX(-100%)" },
          "100%": { transform: "translateX(220%)" },
        },
        "copper-breathe": {
          "0%, 100%": {
            boxShadow: "0 0 0 0 rgba(196, 119, 69, 0.36)",
          },
          "50%": {
            boxShadow: "0 0 0 6px rgba(196, 119, 69, 0)",
          },
        },
      },
      animation: {
        "fade-up": "fade-up 0.48s cubic-bezier(0.22, 1, 0.36, 1) both",
        "fade-in": "fade-in 0.35s ease-out both",
        "page-enter": "page-enter 0.5s cubic-bezier(0.22, 1, 0.36, 1) both",
        "card-stagger": "card-stagger 0.45s cubic-bezier(0.22, 1, 0.36, 1) both",
        "badge-pop": "badge-pop 0.32s cubic-bezier(0.34, 1.56, 0.64, 1) both",
        "shimmer-beam": "shimmer-beam 1.8s cubic-bezier(0.4, 0, 0.2, 1) infinite",
        "copper-breathe": "copper-breathe 2.2s ease-in-out infinite",
      },
    },
  },
  plugins: [],
};
