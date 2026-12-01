"""
Uji otomatis. Jalankan dari folder proyek:
    python -m unittest discover -s tests -v        (tanpa pytest)
    pytest -v                                      (bila pytest terpasang)
"""
import time
import unittest

from app import mckp, service
from app.mckp import Params

try:
    import scipy  # noqa: F401
    HAS_SCIPY = True
except ImportError:
    HAS_SCIPY = False

try:
    from fastapi.testclient import TestClient
    from app.main import app
    HAS_API = True
except Exception:  # fastapi / httpx belum terpasang
    HAS_API = False


def setup(req=None):
    req = req or {}
    prm = service.build_params(req)
    df = service.regional_dataset(req.get("kabupaten_kota", service.PROVINSI))
    items, limits = mckp.load_items(df, prm)
    return prm, items, limits


class TestCorrectness(unittest.TestCase):
    def test_dp_equals_bruteforce_many_scenarios(self):
        for usia in service.PRESETS:
            for alpha in (0.3, 0.5, 0.7):
                for budget in (6000, 9000, 15000):
                    prm, items, limits = setup(dict(usia=usia, alpha=alpha, budget=budget))
                    dp, bf = mckp.solve_dp(items, limits, prm), mckp.solve_bruteforce(items, limits, prm)
                    self.assertEqual(dp["feasible"], bf["feasible"], (usia, alpha, budget))
                    if dp["feasible"]:
                        self.assertAlmostEqual(dp["objective"], bf["objective"], places=9, msg=(usia, alpha, budget))

    @unittest.skipUnless(HAS_SCIPY, "scipy tidak terpasang")
    def test_dp_equals_milp(self):
        for alpha in (0.3, 0.5, 0.7):
            prm, items, limits = setup(dict(alpha=alpha))
            dp, ml = mckp.solve_dp(items, limits, prm), mckp.solve_milp(items, limits, prm)
            self.assertAlmostEqual(dp["objective"], ml["objective"], places=9)

    def test_budget_never_exceeded(self):
        for budget in range(3000, 20001, 500):
            prm, items, limits = setup(dict(budget=budget))
            r = mckp.solve_dp(items, limits, prm)
            if r["feasible"]:
                self.assertLessEqual(r["cost"], budget)

    def test_nutrition_limits_respected(self):
        for usia, v in service.PRESETS.items():
            prm, items, limits = setup(dict(usia=usia))
            r = mckp.solve_dp(items, limits, prm)
            self.assertTrue(r["feasible"], usia)
            self.assertGreaterEqual(r["energy"], v["e_min"] - 0.5)   # toleransi pembulatan 1 kkal
            self.assertLessEqual(r["energy"], v["e_max"] + 0.5)
            self.assertGreaterEqual(r["protein"], v["p_min"] - 0.05)

    def test_group_limits_respected(self):
        prm, items, limits = setup()
        r = mckp.solve_dp(items, limits, prm)
        for g, (lo, hi) in limits.items():
            n = sum(1 for i in r["sel"] if items[i].group == g)
            self.assertTrue(lo <= n <= hi, (g, n))

    def test_dp_beats_or_ties_baselines(self):
        prm, items, limits = setup()
        dp = mckp.solve_dp(items, limits, prm)
        gr = mckp.solve_greedy(items, limits, prm)
        rd = mckp.solve_random(items, limits, prm)
        if gr["feasible"]:
            self.assertGreaterEqual(dp["objective"] + 1e-12, gr["objective"])
        self.assertGreaterEqual(dp["objective"] + 1e-12, rd["objective_best"])

    def test_finer_resolution_never_worse(self):
        p100, i100, l100 = setup(dict(cost_res=100))
        p1, i1, l1 = setup(dict(cost_res=10))
        self.assertGreaterEqual(mckp.solve_dp(i1, l1, p1)["objective"] + 1e-12,
                                mckp.solve_dp(i100, l100, p100)["objective"])


class TestEdgeCases(unittest.TestCase):
    def test_tiny_budget_returns_clear_message(self):
        r = service.run_menu(dict(budget=1000))
        self.assertEqual(r["status"], "tidak_layak")
        self.assertEqual(r["menu"], [])
        self.assertTrue(r["pesan"])

    def test_huge_budget_still_feasible(self):
        r = service.run_menu(dict(budget=100000))
        self.assertEqual(r["status"], "layak")

    def test_impossible_nutrition_is_infeasible(self):
        r = service.run_menu(dict(p_min=500))
        self.assertEqual(r["status"], "tidak_layak")

    def test_bad_inputs_raise(self):
        with self.assertRaises(ValueError):
            service.run_menu(dict(kabupaten_kota="Kota Antah Berantah"))
        with self.assertRaises(ValueError):
            service.run_menu(dict(usia="tidak_ada"))
        with self.assertRaises(ValueError):
            service.run_menu(dict(e_min=800, e_max=500))

    def test_deterministic(self):
        a, b = service.run_menu({}), service.run_menu({})
        self.assertEqual([m["nama"] for m in a["menu"]], [m["nama"] for m in b["menu"]])
        self.assertEqual(a["nilai_gizi"], b["nilai_gizi"])


class TestRegional(unittest.TestCase):
    def test_all_kabkota_work(self):
        for kab in service.kabkota_list():
            r = service.run_menu(dict(kabupaten_kota=kab))
            self.assertEqual(r["status"], "layak", kab)
            self.assertLessEqual(r["total_biaya"], 15000)

    def test_rice_price_changes_by_region(self):
        base = service.regional_dataset(service.PROVINSI).set_index("nama_bahan")["unit_cost"]
        costs = {kab: service.regional_dataset(kab).set_index("nama_bahan").loc["Beras medium", "unit_cost"]
                 for kab in service.kabkota_list()}
        self.assertGreater(len(set(costs.values())), 1)
        self.assertIn(base["Beras medium"], costs.values())

    def test_non_rice_prices_unchanged(self):
        a = service.regional_dataset(service.PROVINSI).set_index("nama_bahan")["unit_cost"]
        b = service.regional_dataset("Kota Surabaya").set_index("nama_bahan")["unit_cost"]
        rice = ["Beras medium", "Beras premium"]
        self.assertTrue((a.drop(rice) == b.drop(rice)).all())


class TestPerformance(unittest.TestCase):
    def test_response_under_500ms(self):
        t0 = time.perf_counter()
        service.run_menu({})
        self.assertLess((time.perf_counter() - t0) * 1000, 500)

    def test_evaluasi_structure(self):
        e = service.run_evaluasi({})
        self.assertTrue(e["dp_sama_dengan_bruteforce"])
        self.assertEqual(len(e["metode"]), 4)


@unittest.skipUnless(HAS_API, "fastapi/httpx belum terpasang -> uji API dilewati")
class TestAPI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = TestClient(app)

    def test_endpoints(self):
        self.assertEqual(self.c.get("/health").json(), {"status": "ok"})
        self.assertIn(service.PROVINSI, self.c.get("/kabkota").json()["daftar"])
        self.assertIn("sd_kelas_tinggi", self.c.get("/preset").json()["preset"])
        self.assertEqual(len(self.c.get("/bahan").json()), 21)
        self.assertEqual(self.c.get("/").status_code, 200)

    def test_menu(self):
        r = self.c.post("/menu", json={"budget": 15000, "kabupaten_kota": "Kota Surabaya"})
        self.assertEqual(r.status_code, 200)
        j = r.json()
        self.assertEqual(j["status"], "layak")
        self.assertLessEqual(j["total_biaya"], 15000)

    def test_validation(self):
        self.assertEqual(self.c.post("/menu", json={"budget": 10}).status_code, 422)
        self.assertEqual(self.c.post("/menu", json={"kabupaten_kota": "xx"}).status_code, 422)

    def test_evaluasi(self):
        j = self.c.post("/evaluasi", json={}).json()
        self.assertTrue(j["dp_sama_dengan_bruteforce"])


if __name__ == "__main__":
    unittest.main()
