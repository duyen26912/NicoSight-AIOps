// Tailwind v4 qua PostCSS: thiếu file này thì @theme / class Tailwind trong app/globals.css không được biên dịch.
const config = {
  plugins: {
    "@tailwindcss/postcss": {},
  },
};

export default config;
