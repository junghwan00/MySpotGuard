# MySpot Guard — 내 자리 지킴이

카페·도서관에서 자리를 비운 사이 노트북/가방/핸드폰이 없어지는 걸 웹캠과
YOLOv5로 자동 감지해 알려주는 개인 소지품 도난·분실 감지 시스템입니다.

모바일 웹 프로그래밍 FinalTerm 프로젝트 (학번 2021105613 신정환).
공통평가02의 YOLOv5 Edge + Django Service + Android Client 구조를 기반으로,
"물건이 사라진 뒤 본인(person)도 돌아오지 않으면 도난 의심으로 판정" 하는
자유기능을 추가했습니다.

## 구성

- `Edge_System/` — **Edge** (YOLOv5): 웹캠 + YOLOv5(COCO 80개 클래스
  사전학습 모델)로 물건 등장/사라짐 감지. 감시 대상(노트북/가방/핸드폰)이
  사라진 뒤 일정 시간 동안 person이 돌아오지 않으면 "도난 의심"으로
  판정해 Service에 게시 (`changedetection.py`).
- `Service_System/` — **Service** (Django): Django REST API (Image Blog,
  토큰 인증, 검색/정렬/페이지네이션 지원).
- `Client_System/` — **Client** (Android): Android 앱. 이미지 목록 화면 +
  "지키기 시작/종료" UI(지킬 물건 등록, 도난 의심 자동 필터, 종료 시 요약).

## 실행 방법

### 1) Service (Django) 먼저 실행

```
cd Service_System
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser   # 최초 1회
python manage.py runserver 0.0.0.0:8000
```

더블클릭 실행: 레포 루트의 `run_server.command`

### 2) Edge (YOLOv5, 웹캠) 실행

```
cd Edge_System
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
python detect.py --weights yolov5s.pt --source 0 --view-img
```

더블클릭 실행:
- `run_myspotguard_webcam.command` — 로컬 서버(`127.0.0.1:8000`)로 전송
- `run_myspotguard_webcam_cloud.command` — 클라우드(PythonAnywhere)로 전송

### 3) Client (Android)

Android Studio로 `Client_System/` 폴더 열기 → 에뮬레이터 또는 실기기에서
실행 → 앱 내 "서버설정" 화면에서 서버 주소를 지정
(에뮬레이터에서 로컬 서버 접속 시 `http://10.0.2.2:8000`, 클라우드는
`https://junghwan.pythonanywhere.com`).

## 필요한 환경변수 (이름만 — 값은 커밋하지 않음)

| 변수명 | 사용처 | 설명 |
|---|---|---|
| `PHOTOBLOG_HOST` | Edge_System (YOLOv5) | Service API 주소. 기본값 `http://127.0.0.1:8000`. 클라우드로 보내려면 `https://junghwan.pythonanywhere.com`로 설정 |
| `DISCORD_WEBHOOK_URL` | Edge_System (YOLOv5) | "도난 의심" 발생 시 실시간 알림을 보낼 Discord 웹훅 URL. 설정 안 해도 다른 기능은 정상 동작(알림만 생략) |
| `EDGE_ADMIN_PASSWORD` | Edge_System (YOLOv5) | Service 로그인(Token 발급)용 admin 계정 비밀번호. 필수 — 설정하지 않으면 Edge 실행 시 에러. 설정 안 하고 로컬에서 테스트하려면 `Edge_System/admin_password.txt`(gitignore됨) 파일에 비밀번호를 적어도 됨 |
| `DJANGO_SECRET_KEY` | Service_System (Django) | Django `SECRET_KEY`. 필수 — 설정하지 않으면 서버 실행 시 에러. 설정 안 하고 로컬에서 테스트하려면 `Service_System/mysite/secret_key.txt`(gitignore됨) 파일에 값을 적어도 됨 |

`PHOTOBLOG_HOST`, `DISCORD_WEBHOOK_URL`은 선택 사항(설정 안 하면 기본값/생략으로 동작)이고,
`EDGE_ADMIN_PASSWORD`, `DJANGO_SECRET_KEY`는 필수 값이며 값 자체는 커밋하지 않습니다.

## 서비스 URL / AI 활용 기록

`url.txt` 참고. 본 프로젝트의 코드 작성·디버깅·문서화 과정에서 Claude(Anthropic)를
활용했습니다.
