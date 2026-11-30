"use client";
import { useRouter } from "next/navigation";
import { Screen } from "@/components/Screen";
import { ActionButton, StateBlock } from "@/components/ui";

/** Figma 'Train / 카메라 권한 필요' (20:840) — 웹 버전이라 브라우저 설정 안내로 문구 조정 */
export default function CameraPermission() {
  const router = useRouter();
  return (
    <Screen
      back
      bottomHeight={116}
      bottom={
        <>
          <ActionButton label="다시 시도" onClick={() => router.replace("/train/camera")} />
          <ActionButton label="영상 가져오기" tone="outline" href="/train/import" />
        </>
      }
    >
      <StateBlock icon="/figma/imgIconCamera-03e66e6f.svg" title="카메라 접근이 필요해요" detail={"실시간 촬영을 하려면 브라우저 설정에서\nABC의 카메라를 켜주세요. (HTTPS 또는 localhost 필요)"} />
    </Screen>
  );
}
