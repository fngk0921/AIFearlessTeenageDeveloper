"use client";
import type { ReactNode } from "react";

/** Figma 세션 설정 행: 라벨 + (−) 값 (+) */
export function StepperRow({ label, value, onMinus, onPlus }: { label: ReactNode; value: ReactNode; onMinus: () => void; onPlus: () => void }) {
  return (
    <div className="flex h-[49px] w-full items-center justify-between">
      <p className="font-kr text-[13px] font-medium leading-[19px] tracking-[-0.13px] text-[#191816]">{label}</p>
      <div className="flex items-center gap-[12px]">
        <button aria-label="줄이기" onClick={onMinus} className="flex size-[35px] cursor-pointer items-center justify-center rounded-[999px] bg-[#ebe9e4]">
          <img alt="" src="/figma/imgIconMinus-2c28caea.svg" className="size-[17px]" />
        </button>
        <p className="min-w-[44px] text-center font-kr text-[15px] font-bold leading-[22px] tracking-[-0.12px] text-[#191816]">{value}</p>
        <button aria-label="늘리기" onClick={onPlus} className="flex size-[35px] cursor-pointer items-center justify-center rounded-[999px] bg-[#ebe9e4]">
          <img alt="" src="/figma/imgIconPlus-699070d1.svg" className="size-[17px]" />
        </button>
      </div>
    </div>
  );
}

/** Figma 토글 (켬 상태는 Figma 에셋 그대로, 끔 상태는 같은 크기의 회색 트랙) */
export function ToggleRow({ label, on, onChange }: { label: ReactNode; on: boolean; onChange: (v: boolean) => void }) {
  return (
    <div className="flex h-[49px] w-full items-center justify-between">
      <p className="font-kr text-[13px] font-medium leading-[19px] tracking-[-0.13px] text-[#191816]">{label}</p>
      <button role="switch" aria-checked={on} onClick={() => onChange(!on)} className="relative h-[27px] w-[46px] cursor-pointer">
        {on ? (
          <img alt="" src="/figma/img1-705c4d3e.svg" className="absolute inset-0 size-full" />
        ) : (
          <span className="absolute inset-0 rounded-[999px] bg-[#dedbd4]">
            <span className="absolute left-[2px] top-[2px] size-[23px] rounded-full bg-white shadow-[0px_1px_1px_rgba(17,17,17,0.08)]" />
          </span>
        )}
      </button>
    </div>
  );
}

export function RowDivider() {
  return <div className="h-px w-full bg-[#dedbd4]" />;
}
