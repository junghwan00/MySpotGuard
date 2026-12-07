# -*- coding: utf-8 -*-
"""
FinalTerm 자유기능(Edge) 단위 테스트 - "내 자리 지킴이(MySpot Guard)"

changedetection.ChangeDetection이 감시 대상 물건(laptop/backpack/cell phone)의
'사라짐(1->0)' 뒤에 RETURN_TIMEOUT_SECONDS 동안 person이 돌아오지 않으면
'도난 의심'으로 판정하는 로직만 떼어내어 검증한다. 실제 웹캠/YOLOv5 모델 없이도
네트워크(requests.post)를 가짜(mock)로 대체해 로직만 빠르게 검증할 수 있다.

실행: python3 test_changedetection.py  (YOLOv5 폴더 안에서)

실제 웹캠+YOLOv5+서버를 모두 연결한 End-to-End 테스트/증빙 캡처는
별도로 run_*.command 스크립트를 통해 진행한다 (이 테스트의 목적이 아님).
"""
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
        names = {0: 'person', 1: 'laptop', 2: 'backpack', 3: 'cell phone'}
        cd = changedetection.ChangeDetection(names)
        img = np.zeros((100, 100, 3), dtype='uint8')
        n = len(names)

        # 1) 노트북이 사라진 뒤 person 없이 10초 경과 -> '도난 의심' 게시되어야 함
        cd.add(names, make_frame(n, [0, 1]), 'runs/detect/exp', img)   # person + laptop 둘 다 있음
        cd.add(names, make_frame(n, []), 'runs/detect/exp', img)      # person도 laptop도 사라짐
        assert 1 in cd.disappear_time
        cd.disappear_time[1] -= timedelta(seconds=10)  # 10초 전에 사라진 것처럼 시간 조작(테스트용)
        calls.clear()
        cd.add(names, make_frame(n, []), 'runs/detect/exp', img)      # 여전히 person 없음 -> timeout 체크
        theft_calls = [c for c in calls if '도난 의심' in c['data'].get('title', '')]
        assert len(theft_calls) == 1, f"10초간 person 미귀환이면 도난 의심 처리되어야 하는데 호출 수={len(theft_calls)}"
        assert 'laptop' in theft_calls[0]['data']['title']
        print("[PASS] 물건 사라진 뒤 10초간 person 미귀환 -> 도난 의심 게시")

        # 2) 같은 물건에 대해 두 번 연속 호출해도 중복으로 또 올라가면 안 됨
        calls.clear()
        cd.add(names, make_frame(n, []), 'runs/detect/exp', img)
        theft_calls2 = [c for c in calls if '도난 의심' in c['data'].get('title', '')]
        assert len(theft_calls2) == 0, "이미 처리된 도난 의심은 중복으로 다시 올라가면 안 됨"
        print("[PASS] 같은 이벤트 중복 전송 방지")

        # 3) 가방이 사라졌지만 person이 바로(timeout 전에) 돌아오면 -> 도난 의심 아님
        cd.add(names, make_frame(n, [0, 2]), 'runs/detect/exp', img)   # person + backpack 등장
        cd.add(names, make_frame(n, [0]), 'runs/detect/exp', img)     # backpack만 사라짐, person은 그대로 있음
        assert 2 not in cd.disappear_time, "person이 계속 화면에 있으면애초에 도난 의심 대상이 아니어야 함"
        print("[PASS] 물건이 사라져도 person이 계속 화면에 있으면 도난 의심 대상 아님")

        # 4) 폰이 사라지고 person도 같이 없어졌다가, timeout 전에 person이 돌아오면 -> 도난 의심 취소
        cd.add(names, make_frame(n, [0, 3]), 'runs/detect/exp', img)   # person + cell phone
        cd.add(names, make_frame(n, []), 'runs/detect/exp', img)      # 둘 다 사라짐
        assert 3 in cd.disappear_time
        cd.disappear_time[3] -= timedelta(seconds=2)  # 아직 timeout(5초) 전
        calls.clear()
        cd.add(names, make_frame(n, [0]), 'runs/detect/exp', img)     # person이 돌아옴 (timeout 전)
        theft_calls4 = [c for c in calls if '도난 의심' in c['data'].get('title', '')]
        assert len(theft_calls4) == 0, "timeout 전에 person이 돌아오면 도난 의심이면 안 됨"
        assert 3 not in cd.disappear_time, "person이 돌아왔으면 대기열에서 제거되어야 함"
        print("[PASS] timeout 전에 person이 돌아오면 도난 의심 취소")

    print("\n모든 MySpot Guard 도난 의심 판정 로직 단위 테스트 통과")


if __name__ == '__main__':
    run_tests()
