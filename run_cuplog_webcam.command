#!/bin/bash
cd "$(dirname "$0")/YOLOv5"
source venv/bin/activate
echo "=== CupLog: 웹캠으로 컵/병 섭취 감지 실행 (F1 Edge) ==="
echo "책상 위에 컵이나 병을 올렸다가 치워보세요. 콘솔에 '섭취 기록(IntakeEvent) 전송 결과' 로그가 뜨면 성공입니다."
echo "종료하려면 영상 창을 선택한 뒤 q 를 누르거나, 이 터미널에서 Ctrl+C 를 누르세요."
echo
python detect.py --weights yolov5s.pt --source 0 --project runs/detect --name exp_cuplog_webcam --view-img 2>&1
echo
echo "완료! 아무 키나 누르면 창이 닫힙니다."
read -n 1
