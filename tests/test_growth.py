import importlib.util, pathlib
p = pathlib.Path(__file__).parents[1] / "custom_components/hetzner_storagebox/growth.py"
spec = importlib.util.spec_from_file_location("growth", p); g = importlib.util.module_from_spec(spec); spec.loader.exec_module(g)
DAY = 86400

def test_no_history_yet():
    s = []
    g.add_sample(s, 0, 100, 3600, 8)
    assert g.growth_per_day(s, 0, 100, 1) is None

def test_growth_24h_and_7d():
    s = []
    # 1 GiB/day, polled every 15 min for 9 days
    for i in range(9 * 96 + 1):
        t = i * 900
        used = int(t / DAY * 2**30)
        g.add_sample(s, t, used, 3600, 8)
    now = 9 * DAY
    used = 9 * 2**30
    assert abs(g.growth_per_day(s, now, used, 1) - 2**30) < 2**20
    assert abs(g.growth_per_day(s, now, used, 7) - 2**30) < 2**20
    assert s[0][0] >= now - 8 * DAY  # pruned
    assert len(s) <= 8 * 24 + 1  # hourly samples only

def test_shrink_is_negative():
    s = [[0, 2**30]]
    assert g.growth_per_day(s, DAY, 0, 1) < 0
