import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // 업로드 영상(수십 MB)을 Route Handler 로 받기 때문에 별도 제한 없음. 서버 파일 시스템(/workspace/shotform-demo)을 씀.
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
