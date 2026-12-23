def test_env_reproduces_committed(env):
    cs = env.committed_sim()
    for iid in (10101, 10614):
        b = env.run_boss(iid)
        assert round(b["sim_total"], 2) == cs[iid]["sim_total"]


def test_team_average_cache_key_follows_the_data(env, tmp_path):
    """새 data/ 를 받으면 전에 잰 팀 평균(TEAM_DMG)을 다시 쓰지 않는다 (2026-12-23: 키가 sim.py 수정 시각만 봐서 옛 값으로 8개가 어긋났다)."""
    files = {"pipeline/sim.py": "a", "config.json": "{}", "data/sources.json": "{}", "data/identities.json": "[]", "data/metrics.json": "[1]",
             "data/sim_team_supply.json": "{}", "data/sim_team_neg.json": "{}", "data/sim_ally_supply.json": "{}",
             "data/sim_assoc.json": "{}"}
    for rel, text in files.items():
        (tmp_path / rel).parent.mkdir(exist_ok=True)
        (tmp_path / rel).write_text(text, encoding="utf-8")
    before = env.cache_key(str(tmp_path))
    (tmp_path / "data/metrics.json").write_text("[2]", encoding="utf-8")
    assert env.cache_key(str(tmp_path)) != before
    (tmp_path / "data/metrics.json").write_text("[1]", encoding="utf-8")
    assert env.cache_key(str(tmp_path)) == before
