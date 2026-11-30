#!/usr/bin/env bash
# 새 머신에서 한 번 실행: venv + 모델 가중치 준비
set -e
cd "$(dirname "$0")"
python3 -m venv venv
. venv/bin/activate
pip install -q --upgrade pip
pip install -q torch torchvision --index-url https://download.pytorch.org/whl/cpu
pip install -q -r requirements.txt
mkdir -p weights
[ -f weights/best_avishah.pt ] || curl -sL -o weights/best_avishah.pt https://github.com/avishah3/AI-Basketball-Shot-Detection-Tracker/raw/master/best.pt
[ -f weights/yolo26m-pose.pt ] || curl -sL -o weights/yolo26m-pose.pt https://github.com/ultralytics/assets/releases/download/v8.4.0/yolo26m-pose.pt
echo "준비 완료"
