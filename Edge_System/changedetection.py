import os
import cv2
import pathlib
import platform
import subprocess
import requests
from datetime import datetime
import discord_notify


class ChangeDetection:
    """
    YOLOv5 검출 결과 중 '새로 나타난(0->1) 객체'만 골라
    PhotoBlogServer(Django REST API)에 자동으로 게시글(사진)을 등록한다.
    (Ch08. Django와 YOLO를 이용한 침입자 감시 시스템 실습 기반, 서버 인증 방식(TokenAuthentication)에 맞춰 조정)

    [FinalTerm 자유기능(Edge), 신규 추가 - "내 자리 지킴이(MySpot Guard)"]
    기존 공통평가02 로직은 0->1(객체 등장) 변화만 감지해서 게시글을 올렸다.
    MySpot Guard는 여기에 추가로, 내가 지키려는 물건(노트북/가방/핸드폰)이
    '있다가 -> 사라지는'(1->0) 순간을 감지하고, 그 뒤 일정 시간(RETURN_TIMEOUT_SECONDS)
    안에 'person'이 화면에 돌아오지 않으면 '도난 의심' 이벤트로 별도 태깅해서
    게시한다 (person이 바로 돌아오면 본인이 직접 치운 것으로 보고 무시한다).
    """

    result_prev = []
    HOST = os.environ.get('PHOTOBLOG_HOST', 'http://127.0.0.1:8000')  # 로컬 기본값, 클라우드 테스트 시 run_detect_cloud.command가 덮어씀
    username = 'admin'

    # FinalTerm 보안 수정: 예전에는 관리자 비밀번호가 저장소에 평문으로 커밋되어 있었다.
    # 환경변수(EDGE_ADMIN_PASSWORD) 또는 gitignore된 admin_password.txt에서 읽어오도록 분리했다.
    @staticmethod
    def _get_admin_password():
        env_pw = os.environ.get('EDGE_ADMIN_PASSWORD')
        if env_pw:
            return env_pw.strip()
        pw_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'admin_password.txt')
        if os.path.exists(pw_path):
            with open(pw_path, 'r', encoding='utf-8') as f:
                pw = f.read().strip()
                if pw:
                    return pw
        raise RuntimeError(
            "Service 로그인 비밀번호가 설정되지 않았습니다. 환경변수 EDGE_ADMIN_PASSWORD를 설정하거나 "
            "admin_password.txt 파일에 비밀번호를 넣어주세요."
        )

    password = _get_admin_password.__func__()
    token = ''
    title = ''
    text = ''

    # FinalTerm 자유기능(Edge): 도난/분실 감시 대상 클래스 (YOLOv5 COCO 사전학습 클래스 그대로 재사용, 추가 학습 불필요)
    WATCHED_CLASSES = {'laptop', 'backpack', 'handbag', 'cell phone'}
    # FinalTerm 오류 수정: 실제 웹캠 테스트 중 같은 가방을 YOLO가 프레임마다
    # 'backpack' 또는 'handbag'로 다르게 인식해, backpack 단일 클래스만 감시하면
    # 'handbag'로 잡힌 순간 사라져도 도난 판정이 시작되지 않는 문제가 있었음.
    # handbag도 감시 대상에 추가해 둘 중 어느 쪽으로 인식되든 추적되게 함.
    PERSON_CLASS = 'person'
    RETURN_TIMEOUT_SECONDS = 5  # 물건이 사라진 뒤 이 시간 안에 person이 안 돌아오면 '도난 의심'
    # FinalTerm 오류 수정(실제 웹캠 테스트 중 발견): 물건을 들고 자리를 뜨는 자연스러운 동작은
    # "물건이 먼저 프레임을 벗어나고 person은 한두 프레임 뒤에 벗어난다" 순서로 일어난다.
    # 기존 로직은 물건이 사라진 바로 그 프레임에 person이 아직 화면에 있으면 무조건 도난 후보에서
    # 제외해버려서, 실제로는 자리를 비웠는데도 '도난 의심'이 한 번도 발동하지 않는 문제가 있었다.
    # person이 "계속" 화면에 있었다고 확정하기 전에 아래 유예시간만큼은 기다려본다.
    GRACE_PERIOD_SECONDS = 2  # 물건이 사라진 뒤 이 시간 동안은 person이 보여도 섣불리 취소하지 않음

    # FinalTerm 오류 수정(실제 웹캠 테스트 중 발견, 두 번째 버그): 자리를 뜰 때 person이 화면
    # 가장자리를 지나가면서 YOLO가 한두 프레임만 person을 "깜빡" 오탐/재탐지하는 경우가 실제로
    # 있었음. 기존 로직은 person이 단 한 프레임이라도 다시 보이면 바로 "돌아왔다"고 판단해
    # '도난 의심'을 취소해버려서, 실제로는 자리를 비웠는데도 이 노이즈 때문에 번번이 취소되어
    # 알림이 끝내 발동하지 않는 문제가 있었다. 그래서 person이 "진짜로 돌아온 것"으로 인정하려면
    # 최소 이 시간 동안은 연속으로 감지되어야 하도록(디바운스) 함.
    RETURN_CONFIRM_SECONDS = 1  # 이 시간 이상 연속으로 감지돼야 "person이 돌아왔다"로 인정

    def __init__(self, names):
        self.result_prev = [0 for i in range(len(names))]
        self.disappear_time = {}   # FinalTerm: {클래스 index: 사라진 시각} - 감시 대상 물건이 사라진 시점
        self.disappear_image = {}  # FinalTerm: {클래스 index: 사라지기 직전 캡처 이미지} - 도난 의심 게시에 증빙으로 첨부
        self.theft_fired = set()   # FinalTerm: 이미 '도난 의심' 처리를 보낸 class index (중복 전송 방지)
        self.person_was_away = {}  # FinalTerm: {클래스 index: 물건이 사라진 뒤 person이 한 번이라도 자리를 비웠는지}
        self._person_raw_state = False       # FinalTerm: 가장 최근에 관측된 person 유무(원시값, 디바운스 전)
        self.person_present_since = datetime.now()  # FinalTerm: 위 원시값이 현재 상태로 유지된 시각(디바운스 기준)

        res = requests.post(self.HOST + '/api-token-auth/', {
            'username': self.username,
            'password': self.password,
        })
        res.raise_for_status()
        self.token = res.json()['token']  # 토큰 저장
        print('ChangeDetection: 로그인 성공, token =', self.token)

    def add(self, names, detected_current, save_dir, image):
        self.title = ''
        self.text = ''
        change_flag = 0  # 변화 감지 플래그
        i = 0
        while i < len(self.result_prev):
            class_name = names[i]

            if self.result_prev[i] == 0 and detected_current[i] == 1:
                change_flag = 1
                self.title = names[i]
                self.text += names[i] + ', '

            elif self.result_prev[i] == 1 and detected_current[i] == 0:
                # FinalTerm(Edge, 신규): 감시 대상 물건이 '사라짐' -> 도난 의심 판정 대기열에 등록
                if class_name in self.WATCHED_CLASSES:
                    self.disappear_time[i] = datetime.now()
                    self.disappear_image[i] = image.copy()
                    self.theft_fired.discard(i)
                    self.person_was_away[i] = False

            i += 1

        self.result_prev = detected_current[:]  # 객체 검출 상태 저장

        if change_flag == 1:
            # FinalTerm 오류/노이즈 수정: 일반 '물건 등장' 알림까지 전부 Discord로
            # 보내면 중요한 '도난 의심' 알림이 묻히고, Discord 쪽에서 429(과다 요청)로
            # 거부당하는 것도 실제로 관찰됨. 블로그 게시(증거 기록)는 그대로 유지하되,
            # 실시간 Discord 알림은 '도난 의심'일 때만 보내도록 범위를 좁힘.
            self.send(save_dir, image, notify_discord=False)

        # FinalTerm(Edge, 신규): 사라진 물건들 중 아직 'person'이 안 돌아온 게 timeout을 넘겼는지 확인
        self._check_theft_timeouts(names, detected_current, save_dir)

    def _check_theft_timeouts(self, names, detected_current, save_dir):
        """FinalTerm 자유기능(Edge), 신규 메서드.
        사라진 감시 대상 물건마다, person이 화면에 돌아왔는지 / 타임아웃을 넘겼는지 확인한다.

        FinalTerm 오류 수정(실제 웹캠 테스트 중 발견): 물건이 사라진 바로 그 순간 person이
        아직 화면에 남아있을 수 있다(들고 일어서는 중 등). 이때 바로 취소해버리면, 물건을 들고
        자리를 뜨는 정상적인 '도난/분실' 시나리오조차 한 번도 감지되지 않는 문제가 있었다.
        그래서 "person이 돌아온 것"과 "person이 애초에 한 번도 자리를 비운 적이 없는 것"을
        구분한다:
        - person이 한 번이라도 자리를 비웠다가 다시 화면에 돌아오면: 본인이 직접 처리한 것으로
          보고 즉시 '도난 의심' 취소.
        - person이 물건이 사라진 뒤로 한 번도 자리를 비운 적이 없다면: GRACE_PERIOD_SECONDS
          동안만 기다려보고(바로 다음 프레임에 자리를 뜰 수도 있으므로), 그 시간이 지나도록
          계속 화면에 있었다면 그때 취소한다.
        - person이 화면에 없는 상태로 RETURN_TIMEOUT_SECONDS를 넘기면: '도난 의심' 이벤트로 게시.
        """
        person_idx = None
        for idx, name in names.items() if isinstance(names, dict) else enumerate(names):
            if name == self.PERSON_CLASS:
                person_idx = idx
                break
        person_raw = person_idx is not None and detected_current[person_idx] == 1

        now = datetime.now()

        # FinalTerm 오류 수정(두 번째 버그): person 원시 감지값을 그대로 쓰지 않고,
        # RETURN_CONFIRM_SECONDS 동안 연속으로 감지된 경우에만 "진짜 돌아옴"으로 인정한다
        # (화면 가장자리에서의 한두 프레임짜리 오탐/깜빡임으로 인한 섣부른 취소 방지).
        if person_raw != self._person_raw_state:
            self._person_raw_state = person_raw
            self.person_present_since = now
        if person_raw and (now - self.person_present_since).total_seconds() >= self.RETURN_CONFIRM_SECONDS:
            person_present = True
        else:
            person_present = False

        for i in list(self.disappear_time.keys()):
            if i in self.theft_fired:
                continue
            elapsed = (now - self.disappear_time[i]).total_seconds()

            if person_present:
                if self.person_was_away.get(i, False):
                    # 자리를 비웠다가 돌아왔다 -> 본인이 직접 처리한 것으로 보고 도난 의심 취소
                    del self.disappear_time[i]
                    del self.disappear_image[i]
                    del self.person_was_away[i]
                elif elapsed >= self.GRACE_PERIOD_SECONDS:
                    # 물건이 사라진 뒤로 person이 한 번도 자리를 비우지 않았다 -> 도난 상황이 아님
                    del self.disappear_time[i]
                    del self.disappear_image[i]
                    del self.person_was_away[i]
                # else: 아직 유예시간 이내 -> 자리를 뜨는 중일 수 있으니 섣불리 취소하지 않는다
                continue

            self.person_was_away[i] = True
            if elapsed >= self.RETURN_TIMEOUT_SECONDS:
                self.send_theft_alert(names[i], save_dir, self.disappear_image[i], elapsed)
                self.theft_fired.add(i)

    def send(self, save_dir, image, notify_discord=True):
        now = datetime.now()
        now_iso = now.isoformat()

        today = datetime.now()
        save_path = pathlib.Path(os.getcwd()) / pathlib.Path(save_dir) / 'detected' / str(today.year) / str(today.month) / str(today.day)
        pathlib.Path(save_path).mkdir(parents=True, exist_ok=True)

        full_path = save_path / '{0}-{1}-{2}-{3}.jpg'.format(today.hour, today.minute, today.second, today.microsecond)

        dst = cv2.resize(image, dsize=(320, 240), interpolation=cv2.INTER_AREA)
        cv2.imwrite(str(full_path), dst)

        # 인증이 필요한 요청에 아래의 headers를 붙임 (TokenAuthentication: "Token <key>")
        headers = {'Authorization': 'Token ' + self.token}

        # Post Create
        data = {
            'title': self.title,
            'text': self.text,
        }
        with open(full_path, 'rb') as f:
            files = {'image': f}
            res = requests.post(self.HOST + '/api_root/Post/', data=data, files=files, headers=headers)
        print('ChangeDetection: 서버 전송 결과', res.status_code, res.text[:200])

        # 공통평가 02 - 편의기능#1: 서버 전송 성공 시 Discord로도 실시간 알림
        # FinalTerm: notify_discord=False(일반 등장 알림)이면 블로그에는 올리되
        # Discord 실시간 알림은 '도난 의심' 이벤트에만 한정한다.
        if res.status_code == 201 and notify_discord:
            discord_notify.send_discord_alert(self.title, self.text, full_path)

    # FinalTerm 제출 규정(작성 규칙): 테스트 데이터(게시글 제목 등)에 학번 뒤 4자리를
    # 넣어 본인이 직접 실행한 화면임을 표시한다. 실제 기능과 무관한 제출용 식별 표시이다.
    STUDENT_ID_SUFFIX = ' (5613)'

    def send_theft_alert(self, class_name, save_dir, image, elapsed_seconds):
        """FinalTerm 자유기능(Edge), 신규 메서드.
        감시 대상 물건이 사라진 뒤 RETURN_TIMEOUT_SECONDS 동안 person이 돌아오지 않으면 호출된다.
        기존 send()와 같은 경로(Post API + 성공 시 Discord 웹훅)를 그대로 재사용하되,
        title/text를 '도난 의심'으로 특별히 표시해서 올린다.
        """
        self.title = '도난 의심: ' + class_name + self.STUDENT_ID_SUFFIX
        self.text = '{0} 사라짐 감지 후 {1:.1f}초간 person 미귀환'.format(class_name, elapsed_seconds)
        self.play_local_alert_sound()
        self.send(save_dir, image)

    def play_local_alert_sound(self):
        """FinalTerm 자유기능(Edge), 신규 메서드.
        핸드폰이 곁에 없거나 Discord 알림을 놓쳐도, '도난 의심'이 발생한 그 순간
        Edge(맥북) 스피커로 즉시 알 수 있도록 로컬 알림음을 재생한다.
        기존 도난 판정/게시(send_theft_alert -> send) 로직과는 완전히 독립적인
        추가 기능이라, 이 함수가 실패해도(예: 소리 장치 없음) 판정/게시 자체에는
        영향을 주지 않는다 (예외를 여기서 전부 삼킴).
        """
        try:
            if platform.system() == 'Darwin':
                subprocess.Popen(
                    ['afplay', '/System/Library/Sounds/Sosumi.aiff'],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
            else:
                print('[MySpot Guard] 로컬 알림음은 현재 macOS(afplay)만 지원함 (무시)')
        except Exception as e:
            print('[MySpot Guard] 로컬 알림음 재생 실패(무시):', e)
