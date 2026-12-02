"""홍원 군주 홍루: [흑수환염[黑獣丸染]] (S3 '흑수들이여 답하라'의 [존명] 연계)."""

NOTE = ("S3 [공격 종료시] 행동 가능한 [몰아침]이 가장 낮은 아군 흑수에게 [몰아침] 1 을 주고 [존명] 명령 (턴당 1회). "
        "[몰아침] 정의: 홍원 군주 홍루와 연계한 횟수, 최댓값 2. [흑수환염] 정의: 연계를 진행한 흑수에 따라 강화, 강화 효과는 중첩, 최댓값 11. "
        "-> S3 공격이 끝날 때마다 [몰아침]이 2 미만인 아군 흑수가 있으면 연계 1번, [흑수환염] 1 (최대 11). "
        "가정: 흑수 소속 덱 (흑수 인격을 가진 수감자 9명 중 5명이 함께 출전, 시뮬 팀원 수와 같게), 그래서 연계 가능 횟수는 5 x 2 = 10. "
        "가정: [존명]은 늘 발동한다 (아군 흑수가 S3 를 쓸 수 있음). 연계한 아군의 S3 일방 공격 피해와 흑수별 강화 효과(받는 피해 -5%, 크리티컬 시 파열 등)는 "
        "그 아군 몫이거나 시뮬 밖이라 넣지 않는다. 패시브의 '[흑수환염] 1 당 피해량 +5% (최대 55%)'를 공통 규칙이 이 장부로 읽는다")
H, LINK = "흑수환염[黑獣丸染]", "몰아침"
SOURCES = {"me": {H}}
S3 = 1061303
MATES, LINK_MAX, H_MAX = 5, 2, 11


def setup(cx):
    cx.mem["links"] = [0] * MATES   # 아군 흑수마다 [몰아침]


def turn_start(cx):
    cx.mem["done"] = False


def attack_end(cx, skill):
    if skill.get("id") != S3 or cx.mem.get("done"):
        return
    cx.mem["done"] = True   # 턴당 1회
    ls = cx.mem["links"]
    k = min(range(len(ls)), key=lambda j: ls[j])
    if ls[k] >= LINK_MAX:
        return
    ls[k] += 1
    if cx.me.get(H) < H_MAX:
        cx.me.add(H, 1)
