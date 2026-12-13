import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        obsidian: {
          DEFAULT: "#121212",
          soft: "#1C1917",
        },
        sand: {
          DEFAULT: "#F4F1EA",
          border: "#E5E0D5",
        },
        espresso: {
          DEFAULT: "#221C18",
        },
        copper: {
          DEFAULT: "#C86D2D",
          gold: "#E6A15C",
        },
      },
      fontFamily: {
        sans: [
          "Inter",
          "ui-sans-serif",
          "system-ui",
          "-apple-system",
          "BlinkMacSystemFont",
          "Segoe UI",
          "sans-serif",
        ],
        mono: ["JetBrains Mono", "Fira Code", "ui-monospace", "SFMono-Regular", "monospace"],
      },
    },
  },
  plugins: [],
};

export default config;
