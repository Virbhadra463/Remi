// Keep the private production gallery separate from the development server.
import { PHASE_DEVELOPMENT_SERVER } from "next/constants.js";

export default function config(phase) {
  return {
    distDir: process.env.VERCEL || phase === PHASE_DEVELOPMENT_SERVER
      ? ".next"
      : ".remi-build",
  };
}
