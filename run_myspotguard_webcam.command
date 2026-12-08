#!/bin/bash
cd "$(dirname "$0")/Edge_System"
source venv/bin/activate
echo "=== MySpot Guard: 웹캠으로 소지품 도난/분실 감지 실행 (Edge) ==="
echo "노트북/가방/핸드폰 중 하나를 화면에 뒀다가, 그 물건과 함께 본인(person)도"
echo "화면 밖으로 나가서 5초 넘게 안 돌아와보세요. 콘솔에 '도난 의심' 제목의"
echo "서버 전송 결과 로그가 뜨면 성공입니다 (본인이 바로 돌아오면 도난 의심 취소됨)."
echo "종료하려면 영상 창을 선택한 뒤 q 를 누르거나, 이 터미널에서 Ctrl+C 를 누르세요."
echo
python detect.py --weights yolov5s.pt --source 0 --project runs/detect --name exp_myspotguard_webcam --view-img 2>&1
echo
echo "완료! 아무 키나 누르면 창이 닫힙니다."
read -n 1
