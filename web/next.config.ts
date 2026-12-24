import type { NextConfig } from "next";

const config: NextConfig = {
  // The site is a view of a public record, so it is plain files: no server to trust or pay for.
  output: "export",
  reactStrictMode: true,
};

export default config;
