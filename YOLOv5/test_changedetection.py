# -*- coding: utf-8 -*-
"""
FinalTerm 자유기능 F1(Edge) 단위 테스트.

changedetection.ChangeDetection이 음료 용기(cup/bottle/wine glass)의
'등장(0->1) -> 사라짐(1->0)'을 한 쌍으로 묶어 '섭취 1건'으로 판정하는 로직만
떼어내어 검증한다. 실제 웹캠/YOLOv5 모델 없이도 네트워크(requests.post)를
가짜(mock)로 대체해 로직만 빠르게 검증할 수 있다.

실행: python3 test_changedetection.py  (YOLOv5 폴더 안에서)

실제 웹캠+YOLOv5+서버를 모두 연결한 End-to-End 테스트/증빙 캡처는
별도로 run_detect*.command 스크립트를 통해 진행한다 (이 테스트의 목적이 아님).
"""
import sys
import numpy as np
from datetime import timedelta
from unittest import mock

calls = []


class FakeResponse:
    def __init__(self, status_code=200, json_data=None, text=''):
        self.status_code = status_code
        self._json = json_data or {}
        self.text = text

    def raise_for_status(self):
        pass

    def json(self):
        return self._json


def fake_post(url, data=None, files=None, headers=None, **kwargs):
    calls.append({'url': url, 'data': dict(data) if data else {}, 'has_files': files is not None})
    if url.endswith('/api-token-auth/'):
        return FakeResponse(200, {'token': 'FAKE_TOKEN'})
    return FakeResponse(201, {'id': 1}, 'ok')


def make_frame(n_classes, active_indices):
    d = [0] * n_classes
    for idx in active_indices:
        d[idx] = 1
    return d


def run_tests():
    with mock.patch('changedetection.requests.post', side_effect=fake_post):
        import changedetection
        names = {0: 'person', 1: 'cup', 2: 'bottle'}
        cd = changedetection.ChangeDetection(names)
        img = np.zeros((100, 100, 3), dtype='uint8')
        n_classes = len(names)

        # 1) 정상 섭취: cup 등장 후 5초 뒤 사라짐 -> IntakeEvent 1건 전송되어야 함
        cd.add(names, make_frame(n_classes, [1]), 'runs/detect/exp', img)
        assert 1 in cd.appear_time
        cd.appear_time[1] -= timedelta(seconds=5)
        calls.clear()
        cd.add(names, make_frame(n_classes, []), 'runs/detect/exp', img)
        intake = [c for c in calls if c['url'].endswith('/api_root/IntakeEvent/')]
        assert len(intake) == 1 and intake[0]['data']['drink_type'] == 'cup'
        print("[PASS] 정상 5초 섭취 -> IntakeEvent 1건 전송")

        # 2) 너무 짧은 노출(1초 미만, MIN_INTAKE_SECONDS=2) -> 전송되면 안 됨
        cd.add(names, make_frame(n_classes, [2]), 'runs/detect/exp', img)
        cd.appear_time[2] -= timedelta(seconds=0.9)
        calls.clear()
        cd.add(names, make_frame(n_classes, []), 'runs/detect/exp', img)
        intake2 = [c for c in calls if c['url'].endswith('/api_root/IntakeEvent/')]
        assert len(intake2) == 0
        print("[PASS] 너무 짧은 노출(오탐) -> 전송 안 함")

        # 3) 너무 긴 방치(MAX_INTAKE_SECONDS=1800초 초과) -> 전송되면 안 됨
        cd.add(names, make_frame(n_classes, [1]), 'runs/detect/exp', img)
        cd.appear_time[1] -= timedelta(seconds=2000)
        calls.clear()
        cd.add(names, make_frame(n_classes, []), 'runs/detect/exp', img)
        intake3 = [c for c in calls if c['url'].endswith('/api_root/IntakeEvent/')]
        assert len(intake3) == 0
        print("[PASS] 너무 오래 방치 -> 전송 안 함")

        # 4) 음료가 아닌 객체(person)는 기존 Post API만 타고, IntakeEvent는 타면 안 됨 (기존 기능 보존 확인)
        calls.clear()
        cd.add(names, make_frame(n_classes, [0]), 'runs/detect/exp', img)
        post_calls = [c for c in calls if c['url'].endswith('/api_root/Post/')]
        intake4 = [c for c in calls if c['url'].endswith('/api_root/IntakeEvent/')]
        assert len(post_calls) == 1
        assert len(intake4) == 0
        print("[PASS] 음료 아닌 객체(person) -> 기존 Post API만 전송, IntakeEvent는 전송 안 함")

    print("\n모든 F1(Edge) 섭취 판정 로직 단위 테스트 통과")


if __name__ == '__main__':
    run_tests()
