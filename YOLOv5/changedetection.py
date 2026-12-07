import os
import cv2
import pathlib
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
    password = '123456'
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

    def __init__(self, names):
        self.result_prev = [0 for i in range(len(names))]
        self.disappear_time = {}   # FinalTerm: {클래스 index: 사라진 시각} - 감시 대상 물건이 사라진 시점
        self.disappear_image = {}  # FinalTerm: {클래스 index: 사라지기 직전 캡처 이미지} - 도난 의심 게시에 증빙으로 첨부
        self.theft_fired = set()   # FinalTerm: 이미 '도난 의심' 처리를 보낸 class index (중복 전송 방지)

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
        - person이 돌아오면: 본인이 직접 치운 것으로 보고 '도난 의심' 취소 (대기열에서 제거)
        - RETURN_TIMEOUT_SECONDS를 넘기도록 person이 안 돌아오면: '도난 의심' 이벤트로 게시
        """
        person_idx = None
        for idx, name in names.items() if isinstance(names, dict) else enumerate(names):
            if name == self.PERSON_CLASS:
                person_idx = idx
                break
        person_present = person_idx is not None and detected_current[person_idx] == 1

        now = datetime.now()
        for i in list(self.disappear_time.keys()):
            if i in self.theft_fired:
                continue
            if person_present:
                # 사람이 돌아왔다 -> 본인이 직접 치운 것으로 보고 도난 의심 취소
                del self.disappear_time[i]
                del self.disappear_image[i]
                continue
            elapsed = (now - self.disappear_time[i]).total_seconds()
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

    def send_theft_alert(self, class_name, save_dir, image, elapsed_seconds):
        """FinalTerm 자유기능(Edge), 신규 메서드.
        감시 대상 물건이 사라진 뒤 RETURN_TIMEOUT_SECONDS 동안 person이 돌아오지 않으면 호출된다.
        기존 send()와 같은 경로(Post API + 성공 시 Discord 웹훅)를 그대로 재사용하되,
        title/text를 '도난 의심'으로 특별히 표시해서 올린다.
        """
        self.title = '도난 의심: ' + class_name
        self.text = '{0} 사라짐 감지 후 {1:.1f}초간 person 미귀환'.format(class_name, elapsed_seconds)
        self.send(save_dir, image)
