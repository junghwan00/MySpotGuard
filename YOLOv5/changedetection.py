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

    [FinalTerm 자유기능 F1(Edge), 신규 추가]
    기존 공통평가02 로직은 0->1(객체 등장) 변화만 감지했다.
    CupLog는 여기에 1->0(객체가 사라짐) 변화도 추가로 감지해서,
    음료 용기가 '등장했다가(책상에 놓임) -> 사라지는(치워짐)' 한 쌍을 '섭취 1건 완료'로 판정한다.
    """

    result_prev = []
    HOST = os.environ.get('PHOTOBLOG_HOST', 'http://127.0.0.1:8000')  # 로컬 기본값, 클라우드 테스트 시 run_detect_cloud.command가 덮어씀
    username = 'admin'
    password = '123456'
    token = ''
    title = ''
    text = ''

    # FinalTerm F1(Edge): 섭취 판정 대상 COCO 클래스 (컵/병/와인잔 - YOLOv5 사전학습 모델 그대로 재사용, 추가 학습 불필요)
    DRINK_CLASSES = {'cup', 'bottle', 'wine glass'}
    MIN_INTAKE_SECONDS = 2      # 이보다 짧게 나타났다 사라지면 오탐(순간적 가림 등)으로 보고 무시
    MAX_INTAKE_SECONDS = 1800   # 30분 넘게 그대로 있다 사라지면 '한 번에 마심'이 아니라고 보고 무시

    def __init__(self, names):
        self.result_prev = [0 for i in range(len(names))]
        self.appear_time = {}   # FinalTerm F1: {클래스 index: 처음 등장한 시각} - 음료 용기가 등장한 시점만 기록
        self.appear_image = {}  # FinalTerm F1: {클래스 index: 등장 당시 캡처 이미지} - 섭취 기록에 증빙으로 첨부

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

                # FinalTerm F1(Edge, 신규): 음료 용기가 '등장'한 시각과 당시 화면을 기록해둔다
                # (바로 전송하지 않고, 나중에 '사라짐'이 짝을 이룰 때까지 기다린다)
                if class_name in self.DRINK_CLASSES:
                    self.appear_time[i] = datetime.now()
                    self.appear_image[i] = image.copy()

            elif self.result_prev[i] == 1 and detected_current[i] == 0:
                # FinalTerm F1(Edge, 신규): 음료 용기가 '사라짐' -> 아까 등장 시각과 짝지어 '섭취 1건'인지 판정
                if class_name in self.DRINK_CLASSES and i in self.appear_time:
                    started_at = self.appear_time.pop(i)
                    appear_image = self.appear_image.pop(i)
                    ended_at = datetime.now()
                    duration = (ended_at - started_at).total_seconds()
                    if self.MIN_INTAKE_SECONDS <= duration <= self.MAX_INTAKE_SECONDS:
                        self.record_intake(class_name, started_at, ended_at, duration, save_dir, appear_image)

            i += 1

        self.result_prev = detected_current[:]  # 객체 검출 상태 저장

        if change_flag == 1:
            self.send(save_dir, image)

    def send(self, save_dir, image):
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
        if res.status_code == 201:
            discord_notify.send_discord_alert(self.title, self.text, full_path)

    def record_intake(self, drink_type, started_at, ended_at, duration_seconds, save_dir, appear_image):
        """FinalTerm 자유기능 F1(Edge), 신규 메서드.
        add()에서 음료 용기의 '등장->사라짐'이 한 쌍으로 확인되면 호출된다.
        등장 당시 캡처 이미지 + 시작/종료 시각 + 지속 시간을 PhotoBlogServer의
        IntakeEvent API(F2, /api_root/IntakeEvent/)로 전송해 '섭취 1건'을 기록한다.
        (기존 send()가 Post API로 보내는 것과 별개의, 완전히 새로운 전송 경로)
        """
        save_path = pathlib.Path(os.getcwd()) / pathlib.Path(save_dir) / 'intake' / str(ended_at.year) / str(ended_at.month) / str(ended_at.day)
        pathlib.Path(save_path).mkdir(parents=True, exist_ok=True)

        full_path = save_path / '{0}-{1}-{2}-{3}.jpg'.format(ended_at.hour, ended_at.minute, ended_at.second, ended_at.microsecond)

        dst = cv2.resize(appear_image, dsize=(320, 240), interpolation=cv2.INTER_AREA)
        cv2.imwrite(str(full_path), dst)

        headers = {'Authorization': 'Token ' + self.token}
        data = {
            'drink_type': drink_type,
            'started_at': started_at.isoformat(),
            'ended_at': ended_at.isoformat(),
            'duration_seconds': duration_seconds,
        }
        with open(full_path, 'rb') as f:
            files = {'image': f}
            res = requests.post(self.HOST + '/api_root/IntakeEvent/', data=data, files=files, headers=headers)
        print('ChangeDetection: 섭취 기록(IntakeEvent) 전송 결과', res.status_code, res.text[:200], '| 지속시간(초)=', round(duration_seconds, 1))
