"use client";
import type { CoachItem, Metric } from "@/lib/types";
import { fmtNum, STATUS_KO, unitKo } from "@/lib/format";

const BAD = /벗어|빠름|느림|부족|안 ?됨|좁|넓|늦|짧|낮|흔들|쏠림|문제|개선|부적/;

export function JudgmentPill({ text }: { text: string }) {
  const na = /판단 불가|불가/.test(text);
  const bad = !na && BAD.test(text);
  return (
    <span
      className={`inline-flex h-[24px] shrink-0 items-center rounded-[999px] px-[10px] font-kr text-[12px] font-medium ${
        bad ? "bg-[#f8e5db] text-[#c93218]" : na ? "bg-[#ebe9e4] text-[#66635d]" : "bg-[#191816] text-[#fffaf2]"
      }`}
    >
      {text}
    </span>
  );
}

/** 코치 기준 항목 한 줄 */
export function CoachRow({ item }: { item: CoachItem }) {
  const na = item.value === null || /판단 불가/.test(item.reliability) || /판단 불가/.test(item.judgment);
  const val = na ? "판단 불가" : `${fmtNum(item.value)}${item.unit ? " " + unitKo(item.unit) : ""}`;
  return (
    <div className="flex w-full flex-col gap-[6px] py-[12px]">
      <div className="flex w-full items-start justify-between gap-[12px]">
        <p className="font-kr text-[15px] font-medium leading-[22px] tracking-[-0.12px] text-[#191816]">{item.label}</p>
        <p className={`shrink-0 text-right font-geist text-[17px] leading-[22px] ${na ? "font-kr text-[13px] text-[#a3a3a3]" : "text-[#111]"}`}>{val}</p>
      </div>
      <div className="flex flex-wrap items-center gap-[6px]">
        {item.judgment && !(na && item.judgment === val) && <JudgmentPill text={item.judgment} />}
        <span className="font-kr text-[12px] text-[#a3a3a3]">
          {item.reliability}
          {item.realtime ? " · 실시간 항목" : ""}
        </span>
      </div>
      {item.note && <p className="font-kr text-[12px] font-normal leading-[18px] tracking-[-0.06px] text-[#66635d]">{item.note}</p>}
    </div>
  );
}

export function MetricRow({ m }: { m: Metric }) {
  const na = m.value === null || m.status === "unavailable";
  const val = na ? "판단 불가" : `${fmtNum(m.value)}${m.plus_minus ? ` ±${Math.round(m.plus_minus)}` : ""} ${unitKo(m.unit)}`;
  return (
    <div className="flex w-full flex-col gap-[4px] py-[10px]">
      <div className="flex w-full items-start justify-between gap-[12px]">
        <p className="font-kr text-[14px] font-medium leading-[20px] text-[#191816]">{m.label}</p>
        <p className={`shrink-0 text-right font-geist text-[15px] leading-[20px] ${na ? "font-kr text-[13px] text-[#a3a3a3]" : "text-[#111]"}`}>{val}</p>
      </div>
      <p className="font-kr text-[12px] leading-[18px] text-[#66635d]">
        {STATUS_KO[m.status || ""] ?? m.status}
        {typeof m.confidence === "number" ? ` · 신뢰도 ${m.confidence.toFixed(2)}` : ""}
        {m.note ? ` · ${m.note}` : ""}
      </p>
    </div>
  );
}

export function ListCard({ children }: { children: React.ReactNode }) {
  return <div className="flex w-full flex-col divide-y divide-[#dedbd4] rounded-[24px] bg-white px-[16px] py-[4px]">{children}</div>;
}

export const GROUP_KO: Record<string, string> = {
  "1_상하체_타이밍": "① 하체-상체 타이밍 (최우선)",
  "2_무게중심_쏠림": "② 무게중심 · 상체 쏠림",
  "3_스탠스": "③ 스탠스",
  "4_정렬": "④ 손목-팔꿈치-골반 정렬",
  "5_고관절": "⑤ 고관절 접힘",
  "6_공_경로": "⑥ 공 올리는 경로",
  "7_타점_하체": "⑦ 타점 · 하체 사용",
  "8_팔로스루_손목": "⑧ 팔로스루 · 손목",
  "9_그립_보조손": "⑨ 그립 · 보조손",
  "10_연속성": "⑩ 동작 연속성",
  "11_측정_한계": "⑪ 측정 한계",
};
