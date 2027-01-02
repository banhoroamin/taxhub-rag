import type { Config } from "tailwindcss";

export default {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: { DEFAULT: "#12161f", soft: "#4a5464", faint: "#8b95a5", hero: "#0c1310" },
        paper: { DEFAULT: "#fbfaf8", card: "#ffffff", line: "#e6e3dd" },
        akzent: { DEFAULT: "#1b4d3e", soft: "#e7f0ec", bright: "#7dbfa3" },
        marker: { DEFAULT: "#fff3b0", rand: "#d9a400" },
        warn: { DEFAULT: "#8a5a00", soft: "#fdf3e0" },
      },
      fontFamily: {
        sans: ["var(--font-inter)", "ui-sans-serif", "system-ui", "sans-serif"],
      },
      boxShadow: {
        premium: "0 1px 2px rgba(12,19,16,0.04), 0 10px 28px -14px rgba(12,19,16,0.16)",
        "premium-lg": "0 2px 6px rgba(12,19,16,0.06), 0 20px 40px -16px rgba(12,19,16,0.22)",
      },
    },
  },
  plugins: [],
} satisfies Config;
