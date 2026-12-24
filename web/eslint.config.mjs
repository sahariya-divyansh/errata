import next from "eslint-config-next/core-web-vitals";
import typescript from "eslint-config-next/typescript";

const config = [
  { ignores: [".next/", "out/", "public/", "next-env.d.ts"] },
  ...next,
  ...typescript,
  {
    // Three.js objects are changed every frame by design; React must not manage them.
    files: ["src/scene/**"],
    rules: { "react-hooks/immutability": "off", "react/no-unknown-property": "off" },
  },
];

export default config;
