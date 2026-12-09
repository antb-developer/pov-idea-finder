import path from "node:path";
import type { NextConfig } from "next";

const config: NextConfig = {
  poweredByHeader: false,
  // Self-contained server (server.js + only the files it needs), run on the owner's server (docs/PANEL.md).
  output: "standalone",
  outputFileTracingRoot: path.join(__dirname),
};

export default config;
