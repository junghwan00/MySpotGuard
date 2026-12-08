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

        # 3) [FinalTerm 오류 수정 재현] 가방이 사라진 바로 그 프레임에 person이 아직
        #    화면에 있어도, 유예시간(GRACE_PERIOD_SECONDS) 전에는 바로 취소하면 안 된다.
        #    (실제 버그: 가방을 들고 일어서는 중이라 person이 한두 프레임 더 보였을 뿐인데,
        #     예전 로직은 이걸 "애초에 안 비웠다"고 오판해서 도난 의심이 한 번도 발동하지 않았음)
        cd.add(names, make_frame(n, [0, 2]), 'runs/detect/exp', img)   # person + backpack 등장
        # person이 이미 한참 전부터 화면에 있던 상태로 간주(디바운스용 기준 시각을 과거로 이동)
        cd.person_present_since -= timedelta(seconds=cd.RETURN_CONFIRM_SECONDS + 1)
        cd.add(names, make_frame(n, [0]), 'runs/detect/exp', img)     # backpack만 사라짐, person은 아직 화면에
        assert 2 in cd.disappear_time, "유예시간 전에는 바로 취소하면 안 됨 (실제 겪은 버그 재현)"
        print("[PASS] 물건 사라진 직후 person이 잠깐 더 보여도 유예시간 전엔 취소 안 함")

        # 3b) person이 그 뒤로도 한 번도 자리를 비우지 않고 유예시간을 넘기면 -> 그때는 취소
        cd.disappear_time[2] -= timedelta(seconds=cd.GRACE_PERIOD_SECONDS + 1)
        cd.add(names, make_frame(n, [0]), 'runs/detect/exp', img)     # person 계속 화면에 있음
        assert 2 not in cd.disappear_time, "person이 끝까지 안 비우고 유예시간을 넘기면 취소되어야 함"
        print("[PASS] person이 끝까지 안 비우면 유예시간 후 도난 의심 취소")

        # 3c) [실제 버그 시나리오 end-to-end] 물건이 먼저 사라지고(그 프레임엔 person 아직 있음),
        #     한 박자 뒤에 person도 같이 사라져서 RETURN_TIMEOUT_SECONDS를 넘기면
        #     -> '도난 의심'이 반드시 발동해야 한다 (예전 로직에서는 절대 발동하지 않던 경우)
        cd.add(names, make_frame(n, [0, 1]), 'runs/detect/exp', img)  # person + laptop 등장 (재사용)
        cd.add(names, make_frame(n, [0]), 'runs/detect/exp', img)    # laptop만 먼저 사라짐 (person은 아직 있음)
        assert 1 in cd.disappear_time
        cd.add(names, make_frame(n, []), 'runs/detect/exp', img)     # 한 박자 뒤에 person도 사라짐
        cd.disappear_time[1] -= timedelta(seconds=cd.RETURN_TIMEOUT_SECONDS + 1)
        calls.clear()
        cd.add(names, make_frame(n, []), 'runs/detect/exp', img)     # 여전히 둘 다 없음 -> timeout 체크
        theft_calls3c = [c for c in calls if '도난 의심' in c['data'].get('title', '')]
        assert len(theft_calls3c) == 1, "물건이 먼저 사라지고 person이 한 박자 뒤에 사라지는 실제 시나리오에서도 도난 의심이 발동해야 함"
        print("[PASS] 물건이 먼저 사라지고 person이 뒤따라 사라지는 실제 시나리오에서도 도난 의심 발동 (버그 재현 테스트)")

        # 4) [FinalTerm 오류 수정 재현 - 두 번째 버그] 폰이 사라지고 person도 같이 없어졌다가,
        #    timeout 전에 person이 돌아오면 -> 도난 의심 취소.
        #    단, 화면 가장자리의 한 프레임짜리 오탐만으로 "돌아왔다"고 판단하면 안 되고
        #    RETURN_CONFIRM_SECONDS 이상 연속으로 감지돼야 진짜 복귀로 인정한다.
        #    (실제 버그: person이 자리를 뜨는 순간 가장자리에서 한두 프레임 깜빡 오탐되어,
        #     이걸 "돌아왔다"고 오판해 매번 취소되는 바람에 도난 의심이 발동하지 않았음)
        cd.add(names, make_frame(n, [0, 3]), 'runs/detect/exp', img)   # person + cell phone
        cd.add(names, make_frame(n, []), 'runs/detect/exp', img)      # 둘 다 사라짐
        assert 3 in cd.disappear_time
        cd.disappear_time[3] -= timedelta(seconds=2)  # 아직 timeout(5초) 전
        calls.clear()
        cd.add(names, make_frame(n, [0]), 'runs/detect/exp', img)     # person이 '한 프레임' 다시 보임 (깜빡임일 수도 있음)
        theft_calls4 = [c for c in calls if '도난 의심' in c['data'].get('title', '')]
        assert len(theft_calls4) == 0, "timeout 전에 person이 돌아오면 도난 의심이면 안 됨"
        assert 3 in cd.disappear_time, "person이 돌아온 바로 그 프레임만으로는 아직 '진짜 돌아옴'으로 확정하면 안 됨 (화면 가장자리 깜빡임 오탐 방지, 실제 겪은 버그 수정)"
        # person이 그 뒤로도 RETURN_CONFIRM_SECONDS 이상 계속 화면에 있으면 그때 비로소 '복귀'로 확정되어 취소
        cd.person_present_since -= timedelta(seconds=cd.RETURN_CONFIRM_SECONDS + 0.5)
        cd.add(names, make_frame(n, [0]), 'runs/detect/exp', img)
        assert 3 not in cd.disappear_time, "person이 일정 시간 이상 연속으로 화면에 있으면 비로소 도난 의심 취소되어야 함"
        print("[PASS] person이 '일정 시간 이상 연속으로' 돌아와야 도난 의심 취소 (한 프레임 깜빡임만으로는 취소 안 함)")

    print("\n모든 MySpot Guard 도난 의심 판정 로직 단위 테스트 통과")


if __name__ == '__main__':
    run_tests()
