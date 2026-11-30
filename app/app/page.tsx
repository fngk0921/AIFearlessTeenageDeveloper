"use client";
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { Screen } from "@/components/Screen";
import { SectionTitle, SessionRow } from "@/components/ui";
import { G } from "@/lib/gradients";
import { krDate, sessionDetail, sessionValue } from "@/lib/format";
import { useProfile, useSessions } from "@/lib/client";
import { WeekStrip } from "@/components/WeekStrip";

/** Figma 'ABC / Home hero / Today workout' (34:1774) */
function TodayHero({ heightCm, distanceM }: { heightCm: number; distanceM: number }) {
  return (
    <Link
      href="/train/shotform"
      className="relative mx-auto block h-[321px] w-[350px] max-w-full overflow-hidden rounded-[28px] shadow-[0px_16px_32px_0px_rgba(17,17,17,0.16)]"
    >
      <div aria-hidden className="absolute inset-0 rounded-[28px]" style={{ backgroundImage: G.homeHero }} />
      <div aria-hidden className="absolute inset-0 rounded-[28px] bg-size-[100px_100px] bg-top-left opacity-40" style={{ backgroundImage: `url("/figma/imgAbcHomeHeroTodayWorkout-f76ac139.png")` }} />
      <div className="absolute left-0 top-0 h-[176px] w-full overflow-hidden">
        <img alt="" src="/figma/imgAbc1-62f1da36.png" className="absolute left-0 top-0 h-[218px] w-full object-cover" />
        <div className="absolute left-0 top-[103px] h-[73px] w-full bg-gradient-to-b from-[rgba(19,18,17,0)] to-[#151515]" />
        <div className="absolute left-0 top-[116px] h-[60px] w-full bg-gradient-to-b from-[rgba(24,20,18,0)] to-[rgba(24,20,18,0.94)]" />
        <div className="absolute left-[12px] top-[12px] flex h-[28px] items-center gap-[6px] rounded-[999px] bg-[rgba(17,17,17,0.35)] px-[10px] backdrop-blur-[16px]">
          <div className="size-[6px] rounded-[99px]" style={{ backgroundImage: G.dot }} />
          <p className="font-kr text-[12px] font-medium text-white">오늘 · 슛폼 교정</p>
        </div>
      </div>
      <div className="absolute left-[18px] right-[18px] top-[182px] flex items-center justify-between">
        <div className="flex flex-col">
          <p className="font-geist text-[11px] font-medium tracking-[0.88px] text-[#a3a3a3]">TODAY’S WORKOUT</p>
          <p className="mt-[3px] font-kr text-[24px] font-normal leading-[26.4px] tracking-[-0.72px] text-white">슛폼 교정</p>
          <p className="mt-[3px] font-kr text-[13px] font-normal text-[#a3a3a3]">
            영상 분석 · 키 {heightCm}cm · 슛 거리 {distanceM}m
          </p>
        </div>
        <div className="flex size-[52px] items-center justify-center rounded-[99px] bg-white">
          <img alt="" src="/figma/imgIconLucidePlay-2cec0b95.svg" className="size-[18px]" />
        </div>
      </div>
      <div className="absolute left-[18px] right-[18px] top-[266px] flex flex-col gap-[8px]">
        <div className="flex items-center justify-between font-kr text-[12px] font-normal leading-[18px] tracking-[-0.06px]">
          <p className="text-[#c7c0b6]">준비</p>
          <p className="text-[#fffaf2]">영상 촬영 · 분석</p>
          <p className="text-[#c7c0b6]">결과 확인</p>
        </div>
        <div className="flex items-center gap-[10px]">
          <div className="h-[2px] w-[70px] rounded-[2px] bg-[rgba(255,250,242,0.23)]" />
          <div className="h-[2px] flex-1 rounded-[2px] bg-[rgba(239,106,56,0.8)]" />
          <div className="h-[2px] w-[73px] rounded-[2px] bg-[rgba(255,250,242,0.23)]" />
        </div>
      </div>
    </Link>
  );
}

export default function Home() {
  const router = useRouter();
  const sessions = useSessions();
  const [profile] = useProfile();
  const [now, setNow] = useState<string | null>(null);
  useEffect(() => {
    if (!localStorage.getItem("abc_onboarded")) router.replace("/onboarding");
    setNow(new Date().toISOString());
  }, [router]);
  const recent = useMemo(() => (sessions ?? []).slice(0, 2), [sessions]);
  return (
    <Screen tab="home">
      <div className="flex flex-col gap-[20px]">
        <div className="flex flex-col gap-[4px] font-kr font-medium">
          <p className="text-[13px] leading-[19px] tracking-[-0.13px] text-[#66635d]">{now ? krDate(now, true) : "\u00a0"}</p>
          <h1 className="text-[34px] leading-[43px] tracking-[-1.088px] text-[#191816]">오늘의 훈련</h1>
        </div>
        <WeekStrip sessions={sessions ?? []} />
        <TodayHero heightCm={profile.heightCm} distanceM={profile.distanceM} />
        <div className="flex flex-col gap-[12px]">
          <SectionTitle
            right={
              <Link href="/history" className="font-kr text-[13px] font-medium leading-[19px] tracking-[-0.13px] text-[#66635d]">
                기록 보기
              </Link>
            }
          >
            최근 훈련
          </SectionTitle>
          <div className="flex flex-col items-center rounded-[24px] bg-white px-[7px]">
            {sessions === null && <div className="h-[64px]" />}
            {sessions && recent.length === 0 && (
              <Link href="/train" className="flex h-[64px] w-full items-center px-[10px] font-kr text-[15px] text-[#66635d]">
                아직 기록이 없어요. 첫 훈련을 시작해 보세요.
              </Link>
            )}
            {recent.map((s, i) => (
              <div key={s.id} className="w-full">
                {i > 0 && <div className="mx-auto h-px w-[330px] max-w-full bg-[#dedbd4]" />}
                <SessionRow
                  title={s.title}
                  detail={sessionDetail(s)}
                  value={s.status === "done" ? sessionValue(s) : "—"}
                  thumb={s.thumb}
                  href={s.status === "done" ? `/result/${encodeURIComponent(s.id)}` : `/analyzing/${encodeURIComponent(s.id)}`}
                />
              </div>
            ))}
          </div>
        </div>
      </div>
    </Screen>
  );
}
