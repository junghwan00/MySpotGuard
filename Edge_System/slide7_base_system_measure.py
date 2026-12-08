# -*- coding: utf-8 -*-
"""
슬라이드 7 증빙: ch08 기본 시스템(공통평가02 완성 코드, 커밋 b786ab9)의
ChangeDetection.add() 로직을 그대로 재현해, '물건이 사라지는' 상황에
실제로 어떻게 반응하는지 측정한다. (서버/Discord로는 전송하지 않음)
실행: Edge_System 폴더 안에서 python3 slide7_base_system_measure.py
"""


class ChangeDetectionCh08Base:
    """b786ab9 커밋 당시 add() 로직 그대로 (0->1 등장만 감지, 1->0 사라짐은 처리 없음)"""
    def __init__(self, names):
        self.result_prev = [0 for _ in range(len(names))]
        self.title = ''
        self.text = ''

    def add(self, names, detected_current, save_dir, image, on_send=None):
        self.title = ''
        self.text = ''
        change_flag = 0
        i = 0
        while i < len(self.result_prev):
            if self.result_prev[i] == 0 and detected_current[i] == 1:
                change_flag = 1
                self.title = names[i]
                self.text += names[i] + ', '
            i += 1
        self.result_prev = detected_current[:]
        if change_flag == 1 and on_send:
            on_send(self.title, self.text)


def make_frame(n, active_indices):
    d = [0] * n
    for idx in active_indices:
        d[idx] = 1
    return d


def main():
    names = {0: 'person', 1: 'laptop'}
    n = len(names)
    cd = ChangeDetectionCh08Base(names)
    img = None  # 이 스크립트는 이미지 데이터를 실제로 쓰지 않음(로직만 측정)
    sent = []

    def on_send(title, text):
        sent.append((title, text))
        print(f"  -> [전송 발생] title={title!r} text={text!r}")

    print("=== ch08 기본 시스템(등장(0->1)만 감지) 동작 측정 ===")
    print("시나리오: person+laptop 존재 -> laptop 사라짐(도난 상황) -> person도 자리 비움 -> 30프레임 동안 미귀환\n")

    frames = [('F1: person+laptop 존재', make_frame(n, [0, 1])),
              ('F2: laptop 사라짐(사람은 아직 있음)', make_frame(n, [0])),
              ('F3: person도 사라짐(자리 완전히 빔)', make_frame(n, []))]
    for k in range(4, 31):
        frames.append((f'F{k}: 계속 아무도 없음(laptop 미귀환)', make_frame(n, [])))

    disappear_events, prev = 0, [0, 0]
    for label, frame in frames:
        for i in range(n):
            if prev[i] == 1 and frame[i] == 0:
                disappear_events += 1
        prev = frame
        cd.add(names, frame, 'runs/detect/exp', img, on_send=on_send)
        print(label, '| 감지 배열 =', frame)

    print(f"\n총 처리 프레임 수: {len(frames)}")
    print(f"실제 발생한 '사라짐(1->0)' 이벤트 수: {disappear_events}  (laptop 1회 + person 1회)")
    print(f"ch08 기본 로직이 서버로 전송(게시)을 발생시킨 횟수: {len(sent)}")
    print("\n결론: ch08 기본 시스템은 '등장'만 감지하도록 설계되어 있어, laptop이 사라지는")
    print("     도난 상황이 30프레임 동안 지속돼도 아무 알림도 보내지 않는다.")


if __name__ == '__main__':
    main()
