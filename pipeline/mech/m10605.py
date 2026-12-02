"""K사 3등급 적출직 직원 홍루: [K사 앰플] (재생 앰플 활성화 패시브)와 '대상 적출' 코인 2."""
import copy
import json
import os
import re

NOTE = ("'대상 적출' 코인 2 \"K사 앰플 만큼 파열 횟수 증가. (K사 앰플 x 5)% 만큼 피해량이 증가함\": 설명문이 K사 앰플을 괄호 없이 써 공통 규칙이 못 읽는다. "
        "TEXT 가 코인 줄의 이름을 [K사 앰플] 로 감싸고 '대상의 파열' 로 주어를 붙여, 공통 규칙(BARE_AMT 계산식 부여, XDMG_A 계산식 피해량)이 "
        "장부 값으로 대상 [파열] 횟수 + 앰플, 피해량 + (앰플 x 5)% 를 낸다 (데이터 부여 GiveBuff..._KCorpSerum 은 자리표시 -1 이라 시뮬이 이미 건너뛴다). "
        "주어는 데이터 부여가 side enemy, target Target 이라 대상. "
        "[K사 앰플] 정의: 턴 시작 시 4 미만이면 최대 체력의 (수치 x 5)% 회복, 4 이상이면 사망. 정적 데이터 NonvolatileBuff 라 줄지 않는다. "
        "패시브 재생 앰플 활성화: 피격 시 현재 체력이 20% 미만이면 체력 90% 회복, K사 앰플 1 (전투 당 1회). "
        "가정: 피격 = 합 패배 (합에서 이기면 적 코인이 모두 깨져 맞지 않는 시뮬 모형), 패닉 턴의 일방 피격은 세지 않는다. "
        "가정: 피격 뒤 체력 = 시뮬 체력 모형 100 x max(hp_min, 1 - hp_turn x 턴 - hp_clash x 합 패배 수) 에서 이번 패배 몫 hp_clash(0.06)를 더 뺀 값. "
        "이 모형에선 8턴 내내 합에서 져도 피격 뒤 체력이 24%(200회 시행 최저 36%)라 패시브는 발동하지 않고 앰플은 0 으로 남는다 (코인 2 의 파열 횟수·피해량 증가도 0). "
        "회복(패시브 90%, 앰플 턴 시작 회복)은 이후 턴의 체력% 상태 값에 더한다 (100 상한). "
        "가정: 수비 스킬 '앰플 주입'([사용시] 다음 턴에 K사 앰플 1)은 시뮬이 수비 스킬을 쓰지 않으므로 뺀다. "
        "가정: 서포트 패시브 고농축 앰플(아군에게 K사 앰플 2)은 이 인격이 출전하면 발동하지 않고, K사 앰플을 주는 다른 인격도 없어 팀 공급 0. "
        "가정: 패시브 발동 뒤 매 턴 자신이 얻는 취약 1 은 받는 피해만 늘리는데 시뮬 체력 모형이 받는 피해를 따로 세지 않아 뺀다")
A = "K사 앰플"
SOURCES = {"me": {A}}
LOW, HEAL, DEATH = 20, 90, 4   # 패시브 문턱 체력%, 패시브 회복%, 앰플 사망 수치
_BARE = re.compile(r"(?<![\w\[])" + re.escape(A) + r"(?![\w\]])")
_SUBJ = re.compile(r"(\[" + re.escape(A) + r"\]\s*만큼\s*)(?=\[?파열)")
_CLASH = []


def _fix(x):
    # 주어 없는 계산식 '증가'는 자기 것으로 읽혀서 "대상의" 를 붙인다
    return _SUBJ.sub(r"\1대상의 ", _BARE.sub(f"[{A}]", x))


def TEXT(ident):
    """코인 설명문의 괄호 없는 K사 앰플 -> [K사 앰플] (공통 규칙 BARE_AMT·XDMG_A 가 읽는 꼴). 사본을 돌려준다."""
    j = copy.deepcopy(ident)
    for s in j["skills"] + j.get("extra_skills", []):
        for c in s["coins"]:
            c["desc_kr"] = [_fix(x) for x in c["desc_kr"]]
    return j


def _hp_clash():
    if not _CLASH:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "config.json"), encoding="utf-8") as f:
            _CLASH.append(float(json.load(f)["assumptions"]["sim_state"].get("hp_clash", 0.06)))
    return _CLASH[0]


def _hp(cx):
    """이번 턴 시뮬 체력 모형 값 + 이 스크립트가 낸 회복 (100 상한)."""
    return min(100.0, cx.mem.get("base", 100.0) + cx.mem.get("heal", 0.0))


def _heal(cx, pct, cur):
    cx.mem["heal"] = cx.mem.get("heal", 0.0) + max(0.0, min(pct, 100.0 - cur))


def turn_start(cx):
    u = cx.me
    cx.mem["base"] = u.state.get("체력%", 100.0)   # 시뮬이 턴마다 모형 값으로 다시 쓴다
    a = u.get(A)
    if 0 < a < DEATH:   # [K사 앰플] 정의: 턴 시작 시 4 미만이면 (수치 x 5)% 회복
        _heal(cx, a * 5, _hp(cx))
    if cx.mem.get("heal"):
        hp = _hp(cx)
        u.state.update({"체력%": hp, "잃은 체력%": 100 - hp})


def turn_end(cx):
    if cx.won or cx.mem.get("fired"):
        return
    hp = _hp(cx) - 100 * _hp_clash()   # 합 패배 피격 뒤 체력
    if hp < LOW:
        cx.mem["fired"] = True
        _heal(cx, HEAL, hp)
        cx.me.add(A, 1)
