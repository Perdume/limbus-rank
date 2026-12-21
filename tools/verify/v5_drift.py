"""V5 원본 판 비교: 기록된 원본 커밋(data/sources.json)과 다른 원본 판(최신 openlethe·story-data)을 같은 독립 판독기로 읽어 견준다.

1) 한쪽에만 있는 인격·E.G.O·기프트
2) 손 입력(manual/static)으로 넣은 항목이 공식 원본에 올라왔을 때, 손 입력값 vs 공식값 (항목별)
3) 그 밖의 항목에서 바뀐 수치(위력·코인·속도·체력·내성·패시브 조건 등)와 바뀐 문구

사용:
  python tools/verify/v5_drift.py <최신 원본 폴더(openlethe·story-data 가 든 곳)> [--json 출력.json] [--all]
  (기록된 쪽은 저장소의 sources/ 를 data/sources.json 커밋에 맞춰 둔 상태여야 한다.)
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SNAP = os.path.join(ROOT, "tests", "verify", "_v5_snap.py")


def snap(sources=None, manual=True):
    env = dict(os.environ)
    env.pop("LIMBUS_V5_SOURCES", None)
    env.pop("LIMBUS_V5_NO_MANUAL", None)
    if sources:
        env["LIMBUS_V5_SOURCES"] = sources
    if not manual:
        env["LIMBUS_V5_NO_MANUAL"] = "1"
    out = os.path.join("/tmp", f"v5_snap_{os.getpid()}_{bool(sources)}_{manual}.json")
    subprocess.run([sys.executable, SNAP, out], check=True, env=env, capture_output=True)
    with open(out, encoding="utf-8") as f:
        return json.load(f)


def diff(a, b, path=""):
    """중첩 dict/list 를 내려가며 다른 잎을 (경로, a, b) 로."""
    if isinstance(a, dict) and isinstance(b, dict):
        out = []
        for k in sorted(set(a) | set(b), key=str):
            out += diff(a.get(k), b.get(k), f"{path}.{k}" if path else str(k))
        return out
    if a != b:
        return [(path, a, b)]
    return []


def entity_diff(a, b):
    """스냅숏 항목 하나: 수치(num·스킬 num·패시브 num)와 문구(text) 를 나눠 다른 곳."""
    num, text = [], []
    num += diff(a.get("num"), b.get("num"), "num")
    text += diff(a.get("text"), b.get("text"), "text")
    for part in ("skills", "passives"):
        sa, sb = a.get(part) or {}, b.get(part) or {}
        for k in sorted(set(sa) | set(sb), key=int):
            xa, xb = sa.get(k), sb.get(k)
            if xa is None or xb is None:
                num.append((f"{part}.{k}", "있음" if xa else None, "있음" if xb else None))
                continue
            num += diff(xa.get("num"), xb.get("num"), f"{part}.{k}.num")
            text += diff(xa.get("text"), xb.get("text"), f"{part}.{k}.text")
    return num, text


def compare(old, new):
    res = {"only_old": {}, "only_new": {}, "manual_vs_official": {}, "changed_num": {}, "changed_text": {}}
    for kind in ("identities", "egos", "gifts"):
        A, B = old[kind], new[kind]
        res["only_old"][kind] = sorted(set(A) - set(B), key=int)
        res["only_new"][kind] = sorted(set(B) - set(A), key=int)
        for k in sorted(set(A) & set(B), key=int):
            n, t = entity_diff(A[k], B[k])
            if A[k].get("manual") and not B[k].get("manual"):
                res["manual_vs_official"].setdefault(kind, {})[k] = {"num": n, "text": t}
                continue
            if n:
                res["changed_num"].setdefault(kind, {})[k] = n
            if t:
                res["changed_text"].setdefault(kind, {})[k] = t
    return res


def short(v, n=160):
    s = json.dumps(v, ensure_ascii=False) if not isinstance(v, str) else v
    return s if len(s) <= n else s[:n] + "…"


def name_of(snap, kind, k):
    x = snap[kind].get(k) or {}
    t = x.get("text") or {}
    return t.get("title_kr") or t.get("name_kr") or t.get("name") or ""


def main():
    latest = sys.argv[1]
    show_all = "--all" in sys.argv
    old = snap(None, True)                 # 기록된 원본 + 손 입력 = data 가 만들어진 입력
    new = snap(latest, False)              # 최신 원본 (공식만)
    res = compare(old, new)
    print(f"기록 원본: {old['sources']} (손 입력 포함), 최신 원본: {new['sources']} (공식만)")
    print(f"거울 던전 번호: {old['mirror_dungeon']} -> {new['mirror_dungeon']}")
    for kind in ("identities", "egos", "gifts"):
        print(f"[{kind}] 기록에만 {res['only_old'][kind]}  최신에만 {res['only_new'][kind]}")
    print("\n== 손 입력 vs 공식 원본")
    for kind, d in res["manual_vs_official"].items():
        for k, v in d.items():
            print(f"  {kind} {k} {name_of(new, kind, k)}: 수치 다른 곳 {len(v['num'])}, 문구 다른 곳 {len(v['text'])}")
            for p, a, b in v["num"][: (None if show_all else 25)]:
                print(f"     수치 {p}: 손 {short(a)}  ->  공식 {short(b)}")
            for p, a, b in v["text"][: (None if show_all else 6)]:
                print(f"     문구 {p}: 손 {short(a, 90)}  ->  공식 {short(b, 90)}")
    print("\n== 공식 원본끼리 바뀐 수치")
    for kind, d in res["changed_num"].items():
        print(f"  [{kind}] {len(d)}개")
        for k, rows in d.items():
            print(f"   {k} {name_of(new, kind, k)}")
            for p, a, b in rows[: (None if show_all else 12)]:
                print(f"     {p}: {short(a)}  ->  {short(b)}")
    print("\n== 공식 원본끼리 바뀐 문구 (개수)")
    for kind, d in res["changed_text"].items():
        print(f"  [{kind}] {len(d)}개: " + ", ".join(f"{k}({len(v)})" for k, v in list(d.items())[: (None if show_all else 40)]))
    if "--json" in sys.argv:
        with open(sys.argv[sys.argv.index("--json") + 1], "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
