/** @type {import('next').NextConfig} */
const nextConfig = {
  // Static export: `next build` writes plain HTML/JS to ./out,
  // which the FastAPI container serves. One container, one port.
  output: "export",
  images: { unoptimized: true },
};

export default nextConfig;
