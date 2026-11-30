"use client";
import { useRef } from "react";
import { useRouter } from "next/navigation";
import { Screen } from "@/components/Screen";
import { Badge, InfoCard, ListMenuRow, MediaCard, PageTitle } from "@/components/ui";
import { setPendingVideo } from "@/lib/client";

/** Figma 'Train / 영상 가져오기' (20:725) */
export default function ImportVideo() {
  const router = useRouter();
  const input = useRef<HTMLInputElement>(null);
  return (
    <Screen back>
      <div className="flex flex-col gap-[24px]">
        <PageTitle title="영상으로 슛폼 분석" sub="몸과 공이 함께 보이는 측면 영상을 골라요." />
        <MediaCard height={177}>
          <Badge className="left-[12px] top-[12px]">측면 촬영</Badge>
        </MediaCard>
        <InfoCard title="촬영 구도">발부터 슈팅 팔까지 화면 안에 들어오면 관절 움직임을 더 잘 볼 수 있어요.</InfoCard>
        <div className="flex w-full flex-col items-center rounded-[24px] bg-white">
          <ListMenuRow title="사진 보관함" detail="기기에 저장된 영상 선택" icon="plus" onClick={() => input.current?.click()} />
        </div>
        <input
          ref={input}
          type="file"
          accept="video/*"
          className="hidden"
          data-testid="video-input"
          onChange={(e) => {
            const f = e.target.files?.[0];
            if (!f) return;
            setPendingVideo(f, "upload");
            router.push("/train/import/confirm");
          }}
        />
      </div>
    </Screen>
  );
}
