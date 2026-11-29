import numpy as np
import pytest

from squall import core


def test_orient_flips_south_first_and_rolls_minus180():
    a = np.arange(3 * 8, dtype=float).reshape(3, 8)  # lat south->north, lon starting at -180
    o = core.orient(a, lat_first=-90.0, lon_first=-180.0)
    assert np.array_equal(o[0], np.roll(a[2], 4))  # first row is north, lon 0 moved to index 0
    assert o[0][0] == a[2][4]


def test_orient_leaves_pangu_order_alone():
    a = np.random.rand(5, 8)
    assert np.array_equal(core.orient(a, 90.0, 0.0), a)


def test_coarse_every_fourth_point():
    a = np.random.rand(721, 1440)
    c = core.coarse(a)
    assert c.shape == (181, 360)
    assert c[1, 1] == a[4, 4]


def test_weights_mean_one_and_poles_zero():
    w = core.weights(181)
    assert abs(w.mean() - 1) < 1e-12
    assert w[0, 0] < 1e-10 and w[-1, 0] < 1e-10


def test_rmse_constant_error():
    a = np.zeros((181, 360))
    assert abs(core.rmse(a + 2.0, a) - 2.0) < 1e-12


def test_perturbed_start_adds_anomaly_and_floors_humidity():
    uh = np.ones((5, 13, 4, 4), np.float32)
    sh = np.ones((4, 4, 4), np.float32)
    um = uh * 3
    mean = uh * 1
    u, s = core.perturbed_start(uh, sh, um, sh, mean, sh)
    assert np.allclose(u[0], 3.0) and np.allclose(s, 1.0)
    u2, _ = core.perturbed_start(uh, sh, uh * -5, sh, mean, sh)
    assert (u2[1] >= 0).all() and np.allclose(u2[0], -5.0)


def test_accum_matches_numpy():
    xs = np.random.rand(7, 3, 4)
    acc = core.Accum()
    for x in xs:
        acc.add({"a": x})
    assert np.allclose(acc.mean["a"], xs.mean(0))
    assert np.allclose(acc.var("a"), xs.var(0, ddof=1))


def test_ets_perfect_and_random():
    o = np.random.rand(181, 360) * 5
    assert core.ets(o, o, 1.0) == pytest.approx(1.0)
    assert core.ets(np.zeros_like(o), o, 1.0) == pytest.approx(0.0)


def test_brier():
    o = (np.random.rand(181, 360) > 0.5).astype(float)
    assert core.brier(o, o) == 0.0
    assert core.brier(1 - o, o) == pytest.approx(1.0)


def test_nearest_index():
    i, j = core.nearest_index(np.array([90.0, 0.0, -90.0, 51.5]), np.array([0.0, -0.1, 359.9, -0.12]))
    assert list(i) == [0, 360, 720, 154]
    assert list(j) == [0, 0, 0, 0]


def test_four_fields():
    u = np.random.rand(5, 13, 2, 2)
    s = np.random.rand(4, 2, 2)
    f = core.four(u, s)
    assert np.array_equal(f["Z500"], u[0, core.LEVELS.index(500)])
    assert np.array_equal(f["T850"], u[2, core.LEVELS.index(850)])
    assert np.array_equal(f["T2m"], s[3]) and np.array_equal(f["U10"], s[1])


def test_town_products():
    from squall import towns
    m = np.zeros((10, 3, 2, 4), np.float16)
    m[:3, :, 0, 0] = -2.0   # 3 of 10 members below freezing at town 0
    m[:, :, 1, 1] = 20.0    # all members strong wind at town 1
    p = towns.products(m)
    assert np.allclose(p["p_frost"][:, 0], 0.3)
    assert np.allclose(p["p_wind"][:, 1], 1.0)
    assert np.allclose(p["p_heat"], 0.0)


def test_png_and_mercator(tmp_path):
    import zlib
    from squall import page
    lat = np.linspace(90, -90, 181)
    rows = page.mercator_rows(lat, 360)
    assert rows[0] == 5 and rows[-1] == 175 and abs(rows[180] - 90) <= 1  # +-85 deg ends, equator mid
    f = np.tile(np.linspace(-30, 30, 181)[:, None], (1, 360))
    p = tmp_path / "x.png"
    page.field_png(f, str(p))
    b = p.read_bytes()
    assert b[:8] == b"\x89PNG\r\n\x1a\n"
    w, h = int.from_bytes(b[16:20], "big"), int.from_bytes(b[20:24], "big")
    assert (w, h) == (1080, 720)
    sm = page.smooth_mercator(f)
    assert abs(sm[360, 0]) < 0.5 and sm[0, 0] < -28 and sm[-1, 0] > 28   # equator ~0; this test field runs -30 (north) to +30 (south)
    lon = np.tile(np.arange(360.0), (181, 1))
    assert np.allclose(page.smooth_mercator(lon)[:, 540], 0.0 + 0.5 * 360 / 1080, atol=0.01)  # lon 0 sits mid-image
    i = b.index(b"IDAT")
    n = int.from_bytes(b[i - 4:i], "big")
    raw = zlib.decompress(b[i + 4:i + 4 + n])
    assert len(raw) == h * (1 + 4 * w)


def test_place_lookup():
    from squall import page
    assert page.place("Quebec, CA") == page.PLACES["Quebec"]
    assert page.place("Czechia, CZ") == page.PLACES["CZ"]


def test_land_points_moves_coastal_town_inland():
    from squall.towns import land_points
    lsm = np.zeros((10, 10))
    lsm[:, 6:] = 1.0                       # land from column 6
    i, j = land_points(np.array([5, 5]), np.array([4, 0]), lsm, reach=3)
    assert (i[0], j[0]) == (5, 6)          # sea point 2 cells from land -> nearest land
    assert (i[1], j[1]) == (5, 9)          # column 0 wraps round: column 9 is land, 1 cell west


def test_perturbation_scale():
    uh = np.ones((5, 13, 2, 2), np.float32)
    sh = np.ones((4, 2, 2), np.float32)
    u, s = core.perturbed_start(uh, sh, uh * 3, sh * 3, uh, sh, alpha=1.5)
    assert np.allclose(u[0], 1 + 1.5 * 2) and np.allclose(s, 1 + 1.5 * 2)


def test_crps_known_values():
    rng = np.random.default_rng(1)
    obs = np.zeros((181, 360))
    one = np.full((1, 181, 360), 2.0)
    two = np.stack([np.full((181, 360), -1.0), np.full((181, 360), 1.0)])
    # a single member: fair CRPS term needs n >= 2, so use two identical members -> CRPS = |x - y|
    assert abs(core.crps_ensemble(np.concatenate([one, one]), obs) - 2.0) < 1e-9
    # members -1 and +1, truth 0: mean|x-y| = 1, pair term = |(-1)-1|*2 / (2*2*1) = 1 -> CRPS 0
    assert abs(core.crps_ensemble(two, obs)) < 1e-9
    # agrees with the slow pairwise formula
    x = rng.normal(size=(7, 181, 360))
    y = rng.normal(size=(181, 360))
    slow = np.mean(np.abs(x - y), 0) - np.abs(x[:, None] - x[None]).sum((0, 1)) / (2 * 7 * 6)
    assert abs(core.crps_ensemble(x, y) - float(np.mean(core.weights(181) * slow))) < 1e-9
