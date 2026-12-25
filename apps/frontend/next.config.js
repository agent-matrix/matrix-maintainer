/** @type {import('next').NextConfig} */

// In the single-container Space only port 7860 (Next.js) is reachable, so the
// browser connects to /ws on the same origin and Next.js proxies it to the
// backend. Rewrites are resolved at build time.
const backendOrigin = (process.env.BACKEND_ORIGIN || "http://127.0.0.1:8000").replace(/\/+$/, "");

const nextConfig = {
  reactStrictMode: true,
  async rewrites() {
    return [{ source: "/ws", destination: `${backendOrigin}/ws` }];
  },
};

module.exports = nextConfig;
