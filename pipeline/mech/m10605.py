"""K사 3등급 적출직 직원 홍루: [K사 앰플] (재생 앰플 활성화 패시브)와 '대상 적출' 코인 2."""
import copy
import re

NOTE = ("'대상 적출' 코인 2 \"K사 앰플 만큼 파열 횟수 증가. (K사 앰플 x 5)% 만큼 피해량이 증가함\": 설명문이 K사 앰플을 괄호 없이 써 공통 규칙이 못 읽는다. "
        "TEXT 가 코인 줄의 이름을 [K사 앰플] 로 감싸고 '대상의 파열' 로 주어를 붙여, 공통 규칙(BARE_AMT 계산식 부여, XDMG_A 계산식 피해량)이 "
        "장부 값으로 대상 [파열] 횟수 + 앰플, 피해량 + (앰플 x 5)% 를 낸다 (데이터 부여 GiveBuff..._KCorpSerum 은 자리표시 -1 이라 시뮬이 이미 건너뛴다). "
        "주어는 데이터 부여가 side enemy, target Target 이라 대상. "
        "[K사 앰플] 정의: 턴 시작 시 4 미만이면 최대 체력의 (수치 x 5)% 회복, 4 이상이면 사망. 정적 데이터 NonvolatileBuff 라 줄지 않는다. "
        "패시브 재생 앰플 활성화: 피격 시 현재 체력이 20% 미만이면 체력 90% 회복, K사 앰플 1 (전투 당 1회). "
        "피격과 체력은 시뮬의 체력 장부(2026-12-07: 적 코인 피해, 회복, 흐트러짐)를 그대로 쓴다: 이번 턴에 맞았고 턴 끝 체력이 20% 미만이면 발동. "
        "회복(패시브 90%, 앰플 턴 시작 회복)은 체력 장부에 더한다 (최대 체력 상한). "
        "가정: 수비 스킬 '앰플 주입'([사용시] 다음 턴에 K사 앰플 1)은 시뮬이 수비 스킬을 쓰지 않으므로 뺀다. "
        "가정: 서포트 패시브 고농축 앰플(아군에게 K사 앰플 2)은 이 인격이 출전하면 발동하지 않고, K사 앰플을 주는 다른 인격도 없어 팀 공급 0. "
        "가정: 패시브 발동 뒤 매 턴 자신이 얻는 취약 1 은 받는 피해만 늘리는데 시뮬 체력 모형이 받는 피해를 따로 세지 않아 뺀다. "
        "TEXT 가 패시브 첫 줄을 뺀다 (2026-12-11 Gemini 대조): 공통 규칙이 같은 줄을 '피격·수비 때 90% 회복, 조건 못 읽음 절반'으로 또 읽어 "
        "맞을 때마다 절반 확률로 90% 회복했다 (전투당 1회·체력 20% 미만 무시, 스크립트 회복과 이중)")
A = "K사 앰플"
SOURCES = {"me": {A}}
LOW, HEAL, DEATH = 20, 90, 4   # 패시브 문턱 체력%, 패시브 회복%, 앰플 사망 수치
_BARE = re.compile(r"(?<![\w\[])" + re.escape(A) + r"(?![\w\]])")
PSV = "피격 시 현재 체력이 최대 체력의 20% 미만이면"   # 스크립트가 맡는 패시브 줄
_SUBJ = re.compile(r"(\[" + re.escape(A) + r"\]\s*만큼\s*)(?=\[?파열)")


def _fix(x):
    # 주어 없는 계산식 '증가'는 자기 것으로 읽혀서 "대상의" 를 붙인다
    return _SUBJ.sub(r"\1대상의 ", _BARE.sub(f"[{A}]", x))


def TEXT(ident):
    """코인 설명문의 괄호 없는 K사 앰플 -> [K사 앰플] (공통 규칙 BARE_AMT·XDMG_A 가 읽는 꼴), 스크립트가 맡는 패시브 줄 빼기. 사본을 돌려준다."""
    j = copy.deepcopy(ident)
    for s in j["skills"] + j.get("extra_skills", []):
        for c in s["coins"]:
            c["desc_kr"] = [_fix(x) for x in c["desc_kr"]]
    for p in j.get("passives", []):
        p["desc_kr"] = "\n".join(x for x in p["desc_kr"].split("\n") if not x.startswith(PSV))
    return j


def _heal(cx, pct):
    u = cx.me
    u.hp = min(cx.hpmax, u.hp + cx.hpmax * pct / 100)


def turn_start(cx):
    a = cx.me.get(A)
    if 0 < a < DEATH:   # [K사 앰플] 정의: 턴 시작 시 4 미만이면 최대 체력의 (수치 x 5)% 회복
        _heal(cx, a * 5)


def turn_end(cx):
    if cx.mem.get("fired") or not cx.hurt:
        return
    if 100 * cx.me.hp / cx.hpmax < LOW:   # 피격 뒤 체력 20% 미만: 90% 회복, K사 앰플 1 (전투당 1회)
        cx.mem["fired"] = True
        _heal(cx, HEAL)
        cx.me.add(A, 1)
