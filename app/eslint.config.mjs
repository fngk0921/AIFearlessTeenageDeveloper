import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";

const eslintConfig = defineConfig([
  ...nextVitals,
  ...nextTs,
  {
    rules: {
      // 디자인 에셋(Figma 다운로드)을 원본 크기 그대로 쓰기 위해 <img> 사용
      "@next/next/no-img-element": "off",
      // localStorage/클라이언트 시각을 hydration 후 읽어오는 패턴
      "react-hooks/set-state-in-effect": "off",
    },
  },
  // Override default ignores of eslint-config-next.
  globalIgnores([
    // Default ignores of eslint-config-next:
    ".next/**",
    "out/**",
    "build/**",
    "next-env.d.ts",
    "design-ref/**",
    "data/**",
  ]),
]);

export default eslintConfig;
