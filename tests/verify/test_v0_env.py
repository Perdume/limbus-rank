def test_env_reproduces_committed(env):
    cs = env.committed_sim()
    for iid in (10101, 10614):
        b = env.run_boss(iid)
        assert round(b["sim_total"], 2) == cs[iid]["sim_total"]
