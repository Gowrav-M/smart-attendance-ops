/** @type {import('next').NextConfig} */
const nextConfig = {
  async redirects() {
    const canonicalHost = "https://attendance.gowrav.tech";
    const legacyVercelHosts = [
      "smart-attendance-ops-one.vercel.app",
      "smart-attendance-ops-gowravm360-6936s-projects.vercel.app",
    ];
    return legacyVercelHosts.flatMap((host) => [
      {
        source: "/",
        has: [{ type: "host", value: host }],
        destination: `${canonicalHost}/`,
        permanent: false,
      },
      {
        source: "/:path((?!api/).+)",
        has: [{ type: "host", value: host }],
        destination: `${canonicalHost}/:path`,
        permanent: false,
      },
    ]);
  },
  async headers() {
    return [
      {
        source: "/sw.js",
        headers: [
          {
            key: "Cache-Control",
            value: "no-cache, no-store, must-revalidate",
          },
          {
            key: "Service-Worker-Allowed",
            value: "/",
          },
        ],
      },
      {
        source: "/manifest.webmanifest",
        headers: [
          {
            key: "Content-Type",
            value: "application/manifest+json",
          },
          {
            key: "Cache-Control",
            value: "public, max-age=3600",
          },
        ],
      },
    ];
  },
  async rewrites() {
    // On Vercel, skip the rewrite — Next.js API routes handle /api/v1/* serverlessly.
    // Locally, proxy only backend-specific endpoints (kiosk, outbox, auth) to FastAPI on port 8000,
    // allowing Next.js native API handlers to serve /api/v1/hermes/* without collision.
    if (process.env.VERCEL) {
      return [];
    }
    return [
      {
        source: "/api/v1/kiosk/:path*",
        destination: "http://127.0.0.1:8000/api/v1/kiosk/:path*",
      },
      {
        source: "/api/v1/outbox/:path*",
        destination: "http://127.0.0.1:8000/api/v1/outbox/:path*",
      },
      {
        source: "/api/v1/auth/:path*",
        destination: "http://127.0.0.1:8000/api/v1/auth/:path*",
      },
      {
        source: "/api/v1/biometrics/:path*",
        destination: "http://127.0.0.1:8000/api/v1/biometrics/:path*",
      },
    ];
  },
};

export default nextConfig;
