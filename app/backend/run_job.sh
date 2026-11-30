#!/usr/bin/env bash
# ABC 분석 작업 실행기: (필요하면 변환) → analyze.py → series.py → job.exit 기록
# usage: run_job.sh <run_dir> <input_video> [analyze.py 추가 인자...]
set -u
RUN_DIR="$1"; shift
INPUT="$1"; shift
SHOTFORM="${SHOTFORM_DIR:-/workspace/shotform-demo}"
HERE="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$RUN_DIR"
LOG="$RUN_DIR/job.log"
echo "[job] start $(date -Iseconds)" >> "$LOG"
VIDEO="$INPUT"
case "${INPUT,,}" in
  *.mp4|*.mov|*.m4v) ;;
  *)
    # 브라우저 녹화(webm 등)는 가변 fps 라 30fps mp4 로 변환해서 분석
    VIDEO="${INPUT%.*}.mp4"
    echo "[job] transcode -> $VIDEO" >> "$LOG"
    ffmpeg -y -loglevel error -i "$INPUT" -r 30 -c:v libx264 -preset veryfast -crf 18 -an "$VIDEO" >> "$LOG" 2>&1 || { echo 1 > "$RUN_DIR/job.exit"; exit 1; }
    ;;
esac
cd "$SHOTFORM" || exit 1
. venv/bin/activate
END_ARG=""
prev=""
for a in "$@"; do
  if [ "$prev" = "--end" ]; then END_ARG="--end $a"; fi
  if [ "$prev" = "--shooter-height-cm" ]; then H_ARG="--shooter-height-cm $a"; fi
  prev="$a"
done
python -u analyze.py "$VIDEO" --out "$RUN_DIR" "$@" >> "$LOG" 2>&1
code=$?
if [ $code -eq 0 ] && [ -f "$RUN_DIR/result.json" ]; then
  echo "[series] 시계열 추출" >> "$LOG"
  python -u "$HERE/series.py" "$RUN_DIR" $END_ARG ${H_ARG:-} >> "$LOG" 2>&1 || echo "[series] 실패(무시)" >> "$LOG"
fi
echo "[job] end code=$code $(date -Iseconds)" >> "$LOG"
echo $code > "$RUN_DIR/job.exit"
exit $code
