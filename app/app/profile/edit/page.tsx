"use client";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Screen } from "@/components/Screen";
import { ActionButton, PageTitle } from "@/components/ui";
import { G } from "@/lib/gradients";
import { useProfile } from "@/lib/client";

function initialsOf(name: string) {
  const t = name.trim();
  if (!t) return "?";
  if (/^[A-Za-z ]+$/.test(t)) return t.split(/\s+/).map((w) => w[0]).join("").slice(0, 2).toUpperCase();
  return t.slice(-2);
}

const field = "h-[54px] w-full rounded-[999px] bg-white px-[16px] font-kr text-[15px] text-[#191816] outline-none focus:ring-2 focus:ring-[#ef6a38]/40";

/** Figma 'Profile / 프로필 편집' (23:1239) + 키(분석 기준) */
export default function EditProfile() {
  const router = useRouter();
  const [p, update] = useProfile();
  const [name, setName] = useState("");
  const [h, setH] = useState("");
  useEffect(() => {
    setName(p.name);
    setH(String(p.heightCm));
  }, [p.name, p.heightCm]);
  return (
    <Screen
      back
      bottom={
        <ActionButton
          label="변경 저장"
          onClick={() => {
            const hv = Number(h);
            update({ name: name.trim() || p.name, initials: initialsOf(name || p.name), heightCm: hv >= 120 && hv <= 230 ? Math.round(hv) : p.heightCm });
            router.back();
          }}
        />
      }
      bottomHeight={54}
    >
      <div className="flex flex-col gap-[24px]">
        <PageTitle title="프로필 편집" />
        <div className="mx-auto flex size-[68px] items-center justify-center rounded-[999px]" style={{ backgroundImage: G.avatar }}>
          <p className="font-geist text-[20px] font-bold text-[#fffaf2]">{initialsOf(name || p.name)}</p>
        </div>
        <label className="flex flex-col gap-[12px]">
          <span className="font-kr text-[15px] font-bold text-[#191816]">표시 이름</span>
          <input className={field} value={name} onChange={(e) => setName(e.target.value)} maxLength={20} />
        </label>
        <label className="flex flex-col gap-[12px]">
          <span className="font-kr text-[15px] font-bold text-[#191816]">키 (cm) · 분석 수치 환산 기준</span>
          <input className={field} value={h} inputMode="numeric" onChange={(e) => setH(e.target.value.replace(/[^\d]/g, ""))} maxLength={3} />
        </label>
      </div>
    </Screen>
  );
}
