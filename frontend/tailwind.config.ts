import type { Config } from "tailwindcss";

// Every colour is a token defined in src/app/globals.css.
const config: Config = {
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: "var(--ink)",
        surface: { 1: "var(--surface-1)", 2: "var(--surface-2)" },
        line: "var(--line)",
        text: "var(--text)",
        muted: "var(--muted)",
        accent: { DEFAULT: "var(--accent)", ink: "var(--accent-ink)" },
        ok: "var(--ok)",
        bad: "var(--bad)",
        warn: "var(--warn)",
      },
      fontFamily: {
        sans: ["IBM Plex Sans", "system-ui", "sans-serif"],
        mono: ["IBM Plex Mono", "ui-monospace", "monospace"],
      },
      fontSize: {
        xs: ["0.75rem", "1.1rem"],
        sm: ["0.8125rem", "1.25rem"],
        base: ["0.9375rem", "1.5rem"],
        lg: ["1.125rem", "1.6rem"],
        xl: ["1.5rem", "1.9rem"],
        "2xl": ["2.25rem", "2.5rem"],
        "3xl": ["3.25rem", "3.4rem"],
      },
    },
  },
  plugins: [],
};

export default config;
