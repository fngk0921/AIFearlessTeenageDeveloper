"use client";
import Link from "next/link";
import { useState } from "react";
import { Screen } from "@/components/Screen";
import { Toast } from "@/components/ui";
import { G } from "@/lib/gradients";

/** Figma 'TrainDrillRow' (4:10 / 4:32) */
function DrillRow({ icon, title, detail, onClick }: { icon: string; title: string; detail: string; onClick: () => void }) {
  return (
    <button onClick={onClick} className="flex h-[76px] w-full cursor-pointer items-center gap-[12px] rounded-[24px] bg-white pl-[12px] pr-[16px] text-left">
      <div className="flex size-[46px] shrink-0 items-center justify-center rounded-[14px] bg-[#f8e5db]">
        <img alt="" src={icon} className="size-[22px]" />
      </div>
      <div className="flex min-w-px flex-1 flex-col items-start">
        <p className="font-kr text-[17px] font-bold leading-[24px] tracking-[-0.289px] text-[#191816]">{title}</p>
        <p className="font-kr text-[12px] font-normal leading-[18px] tracking-[-0.06px] text-[#66635d]">{detail}</p>
      </div>
      <img alt="" src="/figma/imgIconChevron-60ad9a4e.svg" className="size-[16px]" />
    </button>
  );
}

export default function Train() {
  const [toast, setToast] = useState<string | null>(null);
  const soon = (name: string) => {
    setToast(`${name}은 아직 준비 중이에요. 슛폼 교정을 먼저 써 보세요.`);
    setTimeout(() => setToast(null), 2200);
  };
  return (
    <Screen tab="train">
      <Toast msg={toast} />
      <div className="flex flex-col gap-[24px]">
        <div className="flex flex-col gap-[4px] font-normal">
          <h1 className="font-geist text-[40px] leading-[45px] tracking-[-1.6px] text-[#191816]">Train</h1>
          <p className="font-kr text-[15px] leading-[23px] tracking-[-0.165px] text-[#66635d]">오늘 연습할 훈련을 고르세요.</p>
        </div>
        {/* 슛폼 교정 / 추천 훈련 (5:148) */}
        <Link href="/train/shotform" className="relative block h-[175px] w-full overflow-hidden rounded-[28px] bg-[#161513]">
          <img alt="" src="/figma/imgAbc-7119b095.png" className="absolute left-0 top-0 h-[189px] w-full object-cover" />
          <div className="absolute inset-0 bg-gradient-to-b from-[rgba(21,17,15,0)] via-[rgba(21,17,15,0.18)] via-[47%] to-[rgba(21,17,15,0.91)]" />
          <div className="absolute inset-0" style={{ backgroundImage: G.trainHeroGlow }} />
          <div className="absolute left-[17px] top-[99px] flex flex-col gap-[4px]">
            <p className="font-kr text-[28px] font-medium leading-[36px] tracking-[-0.728px] text-[#fffaf2]">슛폼 교정</p>
            <p className="font-kr text-[12px] font-normal leading-[18px] tracking-[-0.06px] text-[#c7c0b6]">릴리스와 팔로우스루를 확인해요.</p>
          </div>
          <div className="absolute left-[16px] top-[14px] flex h-[25px] items-center gap-[4px] rounded-[999px] bg-[rgba(22,21,19,0.81)] px-[8px]">
            <img alt="" src="/figma/img-a98b8a6c.svg" className="size-[6px]" />
            <p className="font-kr text-[12px] font-normal leading-[18px] tracking-[-0.06px] text-[#fffaf2]">동작 분석</p>
          </div>
          <div className="absolute right-[18px] top-[119px] flex size-[40px] items-center justify-center rounded-[999px] bg-[#fffaf2]">
            <img alt="" src="/figma/imgIconArrow-b528da68.svg" className="size-[21px]" />
          </div>
        </Link>
        <div className="flex flex-col gap-[8px]">
          <p className="font-kr text-[17px] font-bold leading-[24px] tracking-[-0.289px] text-[#191816]">훈련 메뉴</p>
          <DrillRow icon="/figma/imgIconTarget-10c301ef.svg" title="자유투 훈련" detail="성공률과 슛 리듬을 기록해요." onClick={() => soon("자유투 훈련")} />
          <DrillRow icon="/figma/imgIconBall-11a97ce4.svg" title="자유 슈팅" detail="코트 어디서든 슛을 쏘고 위치를 기록해요." onClick={() => soon("자유 슈팅")} />
        </div>
        <Link href="/train/import" className="flex h-[44px] w-full items-center gap-[8px] pl-[8px] pr-[16px]">
          <img alt="" src="/figma/imgIconCamera-a0d5e1c6.svg" className="size-[20px]" />
          <p className="flex-1 font-kr text-[15px] font-bold leading-[22px] tracking-[-0.12px] text-[#191816]">내 영상 분석하기</p>
          <img alt="" src="/figma/imgIconChevron-60ad9a4e.svg" className="size-[16px]" />
        </Link>
      </div>
    </Screen>
  );
}
