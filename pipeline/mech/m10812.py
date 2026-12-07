"""가주 후보 이스마엘: 패시브 '파흡자환' 공격 레벨 비교 (2026-12-07 인격별 미반영 점검)."""
import copy

NOTE = ("패시브 '파흡자환'의 '합 진행 시 합을 진행하는 적보다 공격 레벨이 높으면, 합 위력 +1' 과 '… 기본 공격 스킬로 부여하는 [파열] 위력 또는 [파열] 횟수 +1 (턴 당 2회)': "
        "공통 규칙은 공격 레벨 비교를 못 읽어 절반으로 두었다 (미해석 비율에도 안 잡힘). 시뮬의 적 레벨은 인격 레벨과 같고(enemy_level_diff 0) "
        "적 스킬 공격 레벨 보정은 0 으로 보므로, 스킬 공격 레벨 보정(데이터 offense_correction, 이 인격 1~5) + [공격 레벨 증가] 가 0 보다 크면 '높다'. "
        "합 위력 +1: TEXT 가 줄을 지우면 계산식의 패시브 위력(psv_power 1, 늘 켜짐)이 시뮬 합에 그대로 들어가 늘 +1 이 된다 (전에는 그 몫을 빼고 절반). "
        "[파열] +1: 데이터가 [파열]을 주는 코인이 적중하면 위력(위력을 주는 코인) 또는 횟수 1 더 (턴당 2회). TEXT 가 그 줄도 지워 다시 세지 않게 한다")
_L1 = "합 진행 시 합을 진행하는 적보다 공격 레벨이 높으면, 합 위력 +1"
_L2 = "합 진행 시 합을 진행하는 적보다 공격 레벨이 높으면, 기본 공격 스킬로 부여하는 [파열] 위력 또는 [파열] 횟수 +1 (턴 당 2회 발동)"


def TEXT(ident):
    j = copy.deepcopy(ident)
    for p in j["passives"]:
        lines = p["desc_kr"].split("\n")
        p["desc_kr"] = "\n".join(x for x in lines if x.strip() not in (_L1, _L2))
    return j


def setup(cx):
    cx.mem.update(hi=False, amp=0)


def turn_start(cx):
    cx.mem["amp"] = 0


def skill_use(cx, skill):
    hi = (skill.get("offense_correction") or 0) + cx.me.get("공격 레벨 증가") > 0
    cx.mem["hi"] = hi and bool(skill.get("deck_count"))


def coin_hit(cx, skill, i, head, crit):
    if not cx.mem.get("hi") or cx.mem.get("amp", 0) >= 2:
        return
    b = next((b for b in skill.get("buffs", ()) if b.get("keyword") == "Burst" and b.get("side") == "enemy" and b.get("when") == f"coin{i + 1}"), None)
    if b:
        cx.mem["amp"] = cx.mem.get("amp", 0) + 1
        if (b.get("potency") or 0) > 0:
            cx.tg.add("Burst", 1)
        else:
            cx.tg.add("Burst", 0, 1)
