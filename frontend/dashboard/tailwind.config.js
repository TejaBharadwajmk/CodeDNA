/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ["Inter", "ui-sans-serif", "system-ui", "-apple-system", "sans-serif"],
        mono: ["JetBrains Mono", "ui-monospace", "SFMono-Regular", "Menlo", "monospace"],
      },
      colors: {
        canvas: "#0B0F17",
        sidebar: "#101722",
        card: "#151D29",
        surface: "#111C29",
        borderSubtle: "#273344",
        accent: "#38BDF8",
        textPrimary: "#F1F5F9",
        textSecondary: "#94A3B8",
        success: "#22C55E",
        danger: "#EF4444",
        warning: "#F59E0B",
      },
      borderRadius: {
        card: "10px",
      },
    },
  },
  plugins: [],
};
