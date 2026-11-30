import type { Metadata, Viewport } from "next";
import { Geist, Noto_Sans_KR } from "next/font/google";
import "./globals.css";

const geist = Geist({ variable: "--font-geist-sans", subsets: ["latin"], weight: ["300", "400", "500", "600", "700"] });
const noto = Noto_Sans_KR({ variable: "--font-noto-kr", weight: ["400", "500", "700"], preload: false });

export const metadata: Metadata = {
  title: "ABC — AI Basketball Coach",
  description: "슛 영상을 올리면 슛폼을 분석해 주는 AI 농구 코치",
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
  themeColor: "#f4f3f0",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="ko" className={`${geist.variable} ${noto.variable}`}>
      <body>
        <div className="phone-stage">
          <div className="phone" id="phone">
            {children}
          </div>
        </div>
      </body>
    </html>
  );
}
