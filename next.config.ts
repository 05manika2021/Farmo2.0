import type { NextConfig } from 'next'

const nextConfig: NextConfig = {
  // Next only inlines NEXT_PUBLIC_* vars into the browser bundle. Expose the
  // backend base URL explicitly so client code (src/lib/api.ts) can read it.
  env: {
    BACKEND_API_BASE_URL: process.env.BACKEND_API_BASE_URL ?? '',
  },
}

export default nextConfig
