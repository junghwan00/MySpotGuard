#!/bin/bash
cd "$(dirname "$0")/Edge_System"
source venv/bin/activate
echo "=== MySpot Guard: 웹캠 + 클라우드(PythonAnywhere) 단계 연결 증빙용 실행 (Edge) ==="
echo "이 스크립트는 webcam(본인 입력)으로 감지하되, 게시 API를 로컬이 아니라"
echo "https://junghwan.pythonanywhere.com (클라우드)로 전송합니다."
echo
echo "학번 뒤 4자리(5613)는 '도난 의심' 게시글 제목에 자동으로 포함됩니다."
echo
echo "사용법: 노트북/가방/핸드폰 중 하나를 화면에 두고, 그 물건과 함께 본인(person)도"
echo "화면 밖으로 나가서 5초 넘게 안 돌아와보세요. 콘솔에 '도난 의심: ... (5613)'"
echo "제목의 서버 전송 결과(201) 로그가 뜨면 성공입니다."
echo "종료하려면 영상 창을 선택한 뒤 q 를 누르거나, 이 터미널에서 Ctrl+C 를 누르세요."
echo
export PHOTOBLOG_HOST="https://junghwan.pythonanywhere.com"
python detect.py --weights yolov5s.pt --source 0 --project runs/detect --name exp_myspotguard_webcam_cloud --view-img 2>&1
echo
echo "완료! 아무 키나 누르면 창이 닫힙니다."
read -n 1
