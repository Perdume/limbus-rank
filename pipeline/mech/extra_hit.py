"""메커니즘 스크립트가 쓰는 추가 일방 공격 한 번 (패시브가 부르는 '필연쇄' 같은 스킬, 2026-12-07 료슈 인격 점검).

시뮬 본체의 스킬 사용 흐름(합, 규칙 판정, 기프트)을 거치지 않는 근사: 코인을 앞면 확률 0.5 + 정신력/100 으로 굴리고,
피해 = 위력 x 공격 레벨 항 x (1 + 공용 버프·디버프 피해량 + 스킬 피해량) x 크리티컬(1.2 + 크리티컬 피해량).
공용 버프는 sim.std_bonus 와 같은 이름을 읽는다 (자신 피해량·공격 유형 피해량 증가, 공격 위력·공격 레벨 증가, 대상 취약·공격 유형 취약·방어 레벨 감소).
크리티컬 확률은 [호흡] x 5%, 크리티컬이면 [호흡] 횟수 1 감소. 흐트러진 보스 내성 배율과 기프트는 넣지 않는다.
"""


def hit(cx, base, coins, atk="참격", lvl=0, dmg=0.0, crit_dmg=0.0, on_coin=None, mul=1.0, final=0.0, on_sink=None, coin_dmg=None):
    """일방 공격. coins: 더하기 코인 위력 목록. on_coin(i, head, crit) 은 코인 적중마다 (부여·발동 같은 효과).
    mul: 피해 배율 (흐트러진 대상 등, 부르는 쪽이 정함), final: 최종 위력 더하기. coin_dmg: 코인마다 더하는 피해량 (그 코인 줄의 '피해량 +N%').
    코인마다 on_coin 뒤 시뮬 본체처럼 대상 [파열]·[침잠] 피해(위력만큼, 횟수 1 감소)를 키워드 피해로 낸다. on_sink() 는 [침잠] 피해 때.
    돌려주는 값: 직접 피해 합."""
    me, tg, rnd = cx.me, cx.tg, cx.rnd
    if getattr(cx, "xlog", None) is not None:   # 강화·추가 스킬 사용 기록 (sim.run_identity 의 sim_xuse, 2026-12-12)
        cx.xlog.append((("hit", base, tuple(coins)), cx.turn))
    p = max(0.05, min(0.95, 0.5 + me.sp / 100))
    power = base + final + me.get("공격 위력 증가") + me.get(f"{atk} 위력 증가")
    tot = 0.0
    for i, c in enumerate(coins):
        if rnd.random() < p:
            power += c
            head = True
        else:
            head = False
        lv = lvl + me.get("공격 레벨 증가") + tg.get("방어 레벨 감소")
        lvlf = 1 + lv / (abs(lv) + 25)
        up = (min(me.get("피해량 증가"), 10) + min(me.get(f"{atk} 피해량 증가"), 10)
              + min(tg.get("취약"), 10) + min(tg.get(f"{atk} 취약"), 10)) * 0.1
        crit = rnd.random() < min(1.0, me.get("Breath") * 0.05)
        tot += max(0.0, power) * lvlf * (1 + up + dmg + (coin_dmg[i] if coin_dmg else 0.0)) * ((1.2 + crit_dmg) if crit else 1.0) * mul
        if crit:
            me.tick("Breath")
        if on_coin:
            on_coin(i, head, crit)
        for k in ("Burst", "Sinking"):
            v = tg.get(k)
            if v:
                cx.kw += v
                tg.tick(k)
                if k == "Sinking" and on_sink:
                    on_sink()
    return tot


def trigger(cx, kw):
    """대상의 [화상]·[출혈] 발동 한 번: 위력만큼 키워드 피해, 횟수 1 감소. kw 는 'Combustion' / 'Laceration'."""
    v = cx.tg.get(kw)
    if v:
        cx.kw += v
        cx.tg.tick(kw)
