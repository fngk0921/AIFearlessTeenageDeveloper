"use client";
import { useRouter } from "next/navigation";
import { HomeIndicator, StatusBar } from "@/components/Screen";
import { G } from "@/lib/gradients";

/** Figma 'Onboarding / ABC 시작' (23:1663) */
export default function Onboarding() {
  const router = useRouter();
  return (
    <div className="relative h-full w-full overflow-hidden bg-[#161513]">
      <img alt="" src="/figma/imgAbc1-62f1da36.png" className="absolute right-0 top-0 h-[522px] w-[535px] max-w-none object-cover" />
      <div className="absolute left-0 top-0 h-[550px] w-full bg-gradient-to-b from-[rgba(22,21,19,0)] via-[rgba(22,21,19,0.25)] via-[58%] to-[#161513]" />
      <div className="absolute left-0 top-0 h-[520px] w-full" style={{ backgroundImage: G.onboardingGlow }} />
      <div className="absolute left-0 top-[374px] h-[146px] w-full bg-gradient-to-b from-[rgba(22,21,19,0)] to-[#161513]" />
      <StatusBar dark />
      <p className="absolute left-[22px] top-[81px] font-geist text-[20px] font-bold leading-[23px] tracking-[-0.8px] text-[#fffaf2]">ABC</p>
      <div className="absolute left-[30px] right-[30px] top-[calc(100%-400px)] flex flex-col">
        <div className="flex h-[34px] w-[217px] items-center gap-[8px] rounded-[999px] bg-[rgba(255,255,255,0.1)] px-[12px] shadow-[0px_8px_24px_0px_rgba(0,0,0,0.25)] backdrop-blur-[20px]">
          <div className="size-[6px] rounded-[99px]" style={{ backgroundImage: G.dot }} />
          <p className="font-kr text-[13px] font-medium text-[#f2f2f2]">AI 슛폼 분석</p>
        </div>
        <h1 className="mt-[14px] font-kr text-[42px] font-normal leading-[44.1px] tracking-[-1.47px] text-white">
          내 슛을 보고,
          <br />
          다음 슛을 바꿔요
        </h1>
        <p className="mt-[18px] font-kr text-[16px] font-normal leading-[24px] text-[#a3a3a3]">
          농구 연습을 기록하고
          <br />
          나만의 슛폼을 확인하세요.
        </p>
        <button
          onClick={() => {
            localStorage.setItem("abc_onboarded", "1");
            router.replace("/");
          }}
          className="mt-[26px] h-[56px] w-full cursor-pointer rounded-[999px] bg-white font-kr text-[16px] font-bold text-[#111]"
        >
          시작하기
        </button>
        <div className="h-[48px]" />
      </div>
      <HomeIndicator light />
    </div>
  );
}
