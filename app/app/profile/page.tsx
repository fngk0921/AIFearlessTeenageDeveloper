"use client";
import { useState } from "react";
import { Screen } from "@/components/Screen";
import { Divider, ListMenuRow, Toast } from "@/components/ui";
import { G } from "@/lib/gradients";
import { useProfile, useSessions } from "@/lib/client";

/** Figma 'ABC / Profile / Training activity' — 최근 10회 기록의 슛 수를 실제 값으로 */
function Activity({ counts }: { counts: number[] }) {
  const total = counts.reduce((a, b) => a + b, 0);
  const W = 290;
  const max = Math.max(1, ...counts);
  const X = (i: number) => 12 + (counts.length <= 1 ? W / 2 : (i / (counts.length - 1)) * W);
  const Y = (v: number) => 76 - (v / max) * 30;
  const d = counts.map((c, i) => `${i ? "L" : "M"}${X(i).toFixed(1)},${Y(c).toFixed(1)}`).join("");
  return (
    <div className="relative mx-auto h-[198px] w-[350px] max-w-full overflow-hidden rounded-[28px] bg-size-[220px_220px,auto_auto,auto_auto,auto_auto] bg-top-left" style={{ backgroundImage: G.profileActivity }}>
      <div className="absolute left-[18px] right-[18px] top-[18px] flex items-start justify-between">
        <div>
          <p className="font-kr text-[11px] font-medium text-[#a3a3a3]">최근 {counts.length}회 · 분석한 슛</p>
          <p className="mt-[4px] flex items-end gap-[2px]">
            <span className="font-geist text-[40px] font-light leading-[40px] text-white">{total}</span>
            <span className="pb-[2px] font-kr text-[15px] text-[#a3a3a3]">회</span>
          </p>
        </div>
        <div className="flex h-[28px] w-[100px] items-center justify-center rounded-[99px] bg-[rgba(255,255,255,0.08)]">
          <p className="font-kr text-[12px] font-medium text-[#f2f2f2]">회차별 슛</p>
        </div>
      </div>
      <svg className="absolute left-[18px] top-[82px]" width={314} height={104}>
        <line x1={12} x2={302} y1={84} y2={84} stroke="rgba(255,255,255,0.12)" />
        {counts.length > 1 && <path d={d} fill="none" stroke="white" strokeWidth={1.5} />}
        {counts.map((c, i) => {
          const last = i === counts.length - 1;
          return last ? (
            <g key={i}>
              <circle cx={X(i)} cy={Y(c)} r={4.5} fill="#161513" stroke="#ee5a2b" strokeWidth={2.5} />
              <text x={X(i) - 10} y={Y(c) + 4} textAnchor="end" fontSize="10.5" fill="#ee5a2b">
                {c}회
              </text>
            </g>
          ) : (
            <circle key={i} cx={X(i)} cy={Y(c)} r={3} fill="white" stroke="#161513" strokeWidth={1} />
          );
        })}
        {counts.map((_, i) => (
          <text key={i} x={X(i)} y={100} textAnchor="middle" fontSize="10" fill={i === counts.length - 1 ? "white" : "#8c8c8c"} fontFamily="var(--font-geist-sans)">
            {i + 1}
          </text>
        ))}
      </svg>
    </div>
  );
}

/** Figma 'Profile / 내 프로필' (23:1143) */
export default function Profile() {
  const [p] = useProfile();
  const sessions = useSessions();
  const [toast, setToast] = useState<string | null>(null);
  const done = (sessions ?? []).filter((s) => s.status === "done").slice(0, 10).reverse();
  const soon = (t: string) => {
    setToast(`${t} 설정은 준비 중이에요`);
    setTimeout(() => setToast(null), 1800);
  };
  return (
    <Screen tab="profile" top={75}>
      <Toast msg={toast} />
      <div className="flex flex-col gap-[12px]">
        <h1 className="font-kr text-[34px] font-medium leading-[43px] tracking-[-1.088px] text-[#191816]">Profile</h1>
        <div className="flex items-center gap-[16px]">
          <div className="flex size-[68px] items-center justify-center rounded-[999px]" style={{ backgroundImage: G.avatar }}>
            <p className="font-geist text-[20px] font-bold leading-[23px] tracking-[-0.8px] text-[#fffaf2]">{p.initials}</p>
          </div>
          <div className="flex flex-col gap-[4px]">
            <p className="font-kr text-[28px] font-medium leading-[36px] tracking-[-0.728px] text-[#191816]">{p.name}</p>
            <p className="font-kr text-[12px] font-normal leading-[18px] tracking-[-0.06px] text-[#66635d]">개인 프로필 · 키 {p.heightCm}cm</p>
          </div>
        </div>
        <Activity counts={done.map((s) => s.shots)} />
        <div className="flex w-full flex-col items-center rounded-[24px] bg-white">
          <ListMenuRow title="훈련 기록" detail="영상과 분석 결과" href="/history" />
          <Divider />
          <ListMenuRow title="프로필 편집" href="/profile/edit" />
          <Divider />
          <ListMenuRow title="음성 안내" detail={p.voice ? "켬" : "끔"} onClick={() => soon("음성 안내")} />
          <Divider />
          <ListMenuRow title="촬영 및 권한" onClick={() => soon("촬영 및 권한")} />
          <Divider />
          <ListMenuRow title="저장 공간 및 데이터" onClick={() => soon("저장 공간")} />
        </div>
      </div>
    </Screen>
  );
}
