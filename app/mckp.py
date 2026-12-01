"""
mckp.py  --  Optimasi menu MBG sebagai Multiple-Choice Knapsack (MCKP) dengan DP bottom-up.

Jalankan:  python mckp.py [dataset_mbg_final.csv]

Model
  maksimalkan  V = alpha * E/E_target + beta * P/P_target
  dengan       biaya <= anggaran, E_min <= E <= E_max, P >= P_min,
               min_select <= jumlah bahan terpilih per kelompok <= max_select

Catatan desain DP (beda sedikit dari proposal, hasilnya tetap EKSAK):
  Proposal: DP[g, c, e, p] boolean (4 dimensi).
  Di sini : DP[g][c][e] = protein MAKSIMUM yang bisa dicapai.
  Alasan  : untuk (c, e) yang sama, protein lebih besar SELALU lebih baik
            (nilai V naik, dan syarat P >= P_min makin mudah) -> dimensi p dapat dibuang
            tanpa kehilangan optimalitas. Tabel jauh lebih kecil -> jauh lebih cepat.

Diskretisasi (dipakai SAMA oleh DP, brute force, MILP, greedy, acak):
  biaya   : ceil(biaya / cost_res)   (pembulatan ke atas -> anggaran tidak pernah terlampaui)
  energi  : round(kkal)              (1 kkal)
  protein : round(gram * 10)         (0,1 g)
"""
import itertools
import math
import random
import sys
import time
from dataclasses import dataclass

import numpy as np
import pandas as pd


# ----------------------------------------------------------------------------- parameter
@dataclass
class Params:
    budget: int = 15000
    e_min: float = 500      # ASUMSI sementara -> ganti dengan pedoman BGN / AKG
    e_max: float = 700      # ASUMSI sementara
    p_min: float = 18       # ASUMSI sementara (gram)
    e_target: float = 600   # ASUMSI: normalisasi nilai gizi
    p_target: float = 20    # ASUMSI
    alpha: float = 0.5
    beta: float = 0.5
    cost_res: int = 100     # satuan biaya diskret (Rp)


@dataclass
class Item:
    idx: int
    name: str
    group: str
    cost: int       # Rp asli
    energy: float   # kkal asli
    protein: float  # gram asli
    c: int = 0      # diskret
    e: int = 0
    p: int = 0


def load_items(path, prm: Params):
    df = path.copy() if isinstance(path, pd.DataFrame) else pd.read_csv(path)
    df = df.dropna(subset=["unit_cost"]).reset_index(drop=True)
    items = []
    for i, r in df.iterrows():
        it = Item(i, r["nama_bahan"], r["group_id"], int(r["unit_cost"]), float(r["energy_kcal"]),
                  float(r["protein_g"]))
        it.c = math.ceil(it.cost / prm.cost_res - 1e-9)
        it.e = int(round(it.energy))
        it.p = int(round(it.protein * 10))
        items.append(it)
    limits = {g: (int(a.min_select.iloc[0]), int(a.max_select.iloc[0])) for g, a in df.groupby("group_id")}
    return items, limits


def value(e_units, p_units, prm: Params):
    """Nilai gizi dari total energi (kkal) & protein (0,1 g) diskret."""
    return prm.alpha * e_units / prm.e_target + prm.beta * (p_units / 10) / prm.p_target


def _units(prm):
    C = prm.budget // prm.cost_res          # kapasitas biaya (unit); item dibulatkan ke atas
    E = int(prm.e_max)
    Pmin = int(math.ceil(prm.p_min * 10 - 1e-9))
    return C, E, Pmin


def group_options(items, limits, prm):
    """Semua himpunan bagian sah per kelompok (ukuran min..max) -> 'super item' MCKP."""
    C, E, _ = _units(prm)
    groups = {}
    for it in items:
        groups.setdefault(it.group, []).append(it)
    opts = []
    for g, its in groups.items():
        lo, hi = limits[g]
        o = []
        for k in range(lo, hi + 1):
            for comb in itertools.combinations(its, k):
                c = sum(i.c for i in comb); e = sum(i.e for i in comb); p = sum(i.p for i in comb)
                if c <= C and e <= E:
                    o.append((tuple(i.idx for i in comb), c, e, p))
        opts.append((g, o))
    return opts


# ----------------------------------------------------------------------------- hasil
def make_result(method, items, sel, prm, t_ms=None):
    if sel is None:
        return {"method": method, "feasible": False, "time_ms": t_ms}
    ch = [items[i] for i in sel]
    cost = sum(i.cost for i in ch); en = sum(i.energy for i in ch); pr = sum(i.protein for i in ch)
    eu = sum(i.e for i in ch); pu = sum(i.p for i in ch)
    return {"method": method, "feasible": True, "items": [i.name for i in ch], "sel": sorted(sel),
            "cost": cost, "sisa": prm.budget - cost, "energy": round(en, 2), "protein": round(pr, 2),
            "objective": value(eu, pu, prm), "time_ms": t_ms}


def feasible_units(c, e, p, prm):
    C, E, Pmin = _units(prm)
    return c <= C and prm.e_min <= e <= E and p >= Pmin


# ----------------------------------------------------------------------------- 1. DP
def solve_dp(items, limits, prm):
    t0 = time.perf_counter()
    C, E, Pmin = _units(prm)
    groups = group_options(items, limits, prm)
    dp = np.full((C + 1, E + 1), -1, dtype=np.int32)   # -1 = tidak tercapai, selain itu = protein maks
    dp[0, 0] = 0
    decisions = []
    for _, opts in groups:
        new = np.full_like(dp, -1)
        dec = np.full(dp.shape, -1, dtype=np.int32)
        for k, (_, c, e, p) in enumerate(opts):
            src = dp[: C + 1 - c, : E + 1 - e]
            cand = np.where(src >= 0, src + p, -1)
            dst = new[c:, e:]
            better = cand > dst           # '>' tegas -> tie-break: opsi pertama (deterministik)
            dst[better] = cand[better]
            dview = dec[c:, e:]
            dview[better] = k
        dp = new
        decisions.append(dec)
    # ---- pilih state akhir terbaik
    cs, es = np.indices(dp.shape)
    ok = (dp >= Pmin) & (es >= prm.e_min) & (es <= E)
    if not ok.any():
        return make_result("DP", items, None, prm, (time.perf_counter() - t0) * 1000)
    val = np.where(ok, prm.alpha * es / prm.e_target + prm.beta * (dp / 10) / prm.p_target, -np.inf)
    best = val.max()
    cand = np.argwhere(val >= best - 1e-12)
    c, e = min(map(tuple, cand), key=lambda t: (t[0], t[1]))   # tie-break: biaya terendah
    # ---- backtracking
    sel = []
    for g in range(len(groups) - 1, -1, -1):
        k = decisions[g][c, e]
        ids, oc, oe, _ = groups[g][1][k]
        sel.extend(ids)
        c -= oc; e -= oe
    return make_result("DP (MCKP)", items, sel, prm, (time.perf_counter() - t0) * 1000)


# ----------------------------------------------------------------------------- 2. brute force
def solve_bruteforce(items, limits, prm):
    t0 = time.perf_counter()
    groups = group_options(items, limits, prm)
    best, best_sel = -1e18, None
    for combo in itertools.product(*[o for _, o in groups]):
        c = sum(x[1] for x in combo); e = sum(x[2] for x in combo); p = sum(x[3] for x in combo)
        if not feasible_units(c, e, p, prm):
            continue
        v = value(e, p, prm)
        if v > best + 1e-12:
            best, best_sel = v, [i for x in combo for i in x[0]]
    return make_result("Brute force", items, best_sel, prm, (time.perf_counter() - t0) * 1000)


# ----------------------------------------------------------------------------- 3. MILP (scipy)
def solve_milp(items, limits, prm):
    try:
        from scipy.optimize import Bounds, LinearConstraint, milp
    except ImportError:
        return None
    t0 = time.perf_counter()
    n = len(items)
    C, E, Pmin = _units(prm)
    c = np.array([i.c for i in items]); e = np.array([i.e for i in items]); p = np.array([i.p for i in items])
    obj = -(prm.alpha * e / prm.e_target + prm.beta * (p / 10) / prm.p_target)
    cons = [LinearConstraint(c, -np.inf, C), LinearConstraint(e, prm.e_min, E),
            LinearConstraint(p, Pmin, np.inf)]
    for g, (lo, hi) in limits.items():
        row = np.array([1.0 if i.group == g else 0.0 for i in items])
        cons.append(LinearConstraint(row, lo, hi))
    res = milp(obj, constraints=cons, integrality=np.ones(n), bounds=Bounds(0, 1))
    ms = (time.perf_counter() - t0) * 1000
    if not res.success:
        return make_result("MILP (scipy)", items, None, prm, ms)
    sel = [i for i in range(n) if res.x[i] > 0.5]
    return make_result("MILP (scipy)", items, sel, prm, ms)


# ----------------------------------------------------------------------------- 4. greedy
def solve_greedy(items, limits, prm):
    """Greedy rasio nilai/biaya: penuhi min_select dulu, lalu tambah bahan rasio terbaik."""
    t0 = time.perf_counter()
    C, E, Pmin = _units(prm)
    v = {i.idx: value(i.e, i.p, prm) / max(i.c, 1) for i in items}
    cnt = {g: 0 for g in limits}
    sel, c, e, p = [], 0, 0, 0

    def add(i):
        nonlocal c, e, p
        sel.append(i.idx); cnt[i.group] += 1; c += i.c; e += i.e; p += i.p

    def can(i):
        return cnt[i.group] < limits[i.group][1] and c + i.c <= C and e + i.e <= E

    for g, (lo, _) in limits.items():                     # tahap 1: kelompok wajib
        pool = sorted([i for i in items if i.group == g], key=lambda i: -v[i.idx])
        for i in pool:
            if cnt[g] >= lo:
                break
            if can(i):
                add(i)
    for i in sorted(items, key=lambda i: -v[i.idx]):       # tahap 2: sisa anggaran
        if i.idx not in sel and can(i):
            add(i)
    ms = (time.perf_counter() - t0) * 1000
    r = make_result("Greedy (nilai/biaya)", items, sel, prm, ms)
    r["feasible"] = feasible_units(c, e, p, prm) and all(cnt[g] >= limits[g][0] for g in limits)
    return r


# ----------------------------------------------------------------------------- 5. acak
def solve_random(items, limits, prm, trials=2000, seed=42):
    rng = random.Random(seed)
    C, E, Pmin = _units(prm)
    by = {}
    for i in items:
        by.setdefault(i.group, []).append(i)
    vals, best, best_sel = [], -1e18, None
    for _ in range(trials):
        sel = []
        for g, (lo, hi) in limits.items():
            sel += [i.idx for i in rng.sample(by[g], rng.randint(lo, hi))]
        c = sum(items[i].c for i in sel); e = sum(items[i].e for i in sel); p = sum(items[i].p for i in sel)
        if feasible_units(c, e, p, prm):
            v = value(e, p, prm); vals.append(v)
            if v > best:
                best, best_sel = v, sel
    r = make_result("Acak (rata-rata layak)", items, best_sel, prm)
    r["feasible_rate"] = len(vals) / trials
    r["objective"] = float(np.mean(vals)) if vals else None
    r["objective_best"] = best if vals else None
    return r


# ----------------------------------------------------------------------------- pelaporan
def show(r):
    if not r["feasible"]:
        print(f"  {r['method']:<24} TIDAK LAYAK")
        return
    obj = f"{r['objective']:.6f}" if r.get("objective") is not None else "-"
    t = f"{r['time_ms']:.1f} ms" if r.get("time_ms") is not None else ""
    print(f"  {r['method']:<24} V={obj}  biaya=Rp{r['cost']:,}  E={r['energy']} kkal  P={r['protein']} g  {t}")
    print(f"      -> {', '.join(r['items'])}")


def main(path):
    prm = Params()
    items, limits = load_items(path, prm)
    print(f"{len(items)} bahan, batas kelompok: {limits}")
    print(f"Anggaran Rp{prm.budget:,} | E {prm.e_min}-{prm.e_max} kkal | P >= {prm.p_min} g | "
          f"alpha/beta {prm.alpha}/{prm.beta} | resolusi Rp{prm.cost_res}\n")

    print("== Perbandingan metode")
    dp = solve_dp(items, limits, prm); show(dp)
    bf = solve_bruteforce(items, limits, prm); show(bf)
    ml = solve_milp(items, limits, prm)
    if ml: show(ml)
    gr = solve_greedy(items, limits, prm); show(gr)
    rd = solve_random(items, limits, prm)
    print(f"  {rd['method']:<24} V={rd['objective']:.6f} (terbaik {rd['objective_best']:.6f}), "
          f"{rd['feasible_rate']:.1%} undian menu layak")

    print("\n== Uji kebenaran")
    assert dp["feasible"], "DP tidak menemukan solusi layak"
    assert abs(dp["objective"] - bf["objective"]) < 1e-9, "DP != brute force"
    print("  DP == brute force   : OK")
    if ml:
        assert abs(dp["objective"] - ml["objective"]) < 1e-9, "DP != MILP"
        print("  DP == MILP          : OK")
    assert dp["cost"] <= prm.budget
    print(f"  Biaya <= anggaran   : OK (Rp{dp['cost']:,})")
    gap = (dp["objective"] - gr["objective"]) / dp["objective"] * 100 if gr["feasible"] else float("nan")
    print(f"  Greedy layak?       : {gr['feasible']}  | selisih DP vs greedy: {gap:.2f}%")

    print("\n== Sensitivitas alpha/beta")
    for a in (0.3, 0.5, 0.7):
        p2 = Params(alpha=a, beta=round(1 - a, 1))
        r = solve_dp(items, limits, p2)
        print(f"  {a}/{p2.beta}: " + (f"biaya Rp{r['cost']:,}, {r['energy']} kkal, {r['protein']} g | "
              + ", ".join(r['items']) if r['feasible'] else "tidak layak"))

    print("\n== Sensitivitas resolusi biaya (Rp1 vs Rp10 vs Rp100)")
    for res in (100, 10, 1):
        p2 = Params(cost_res=res)
        it2, lim2 = load_items(path, p2)
        r = solve_dp(it2, lim2, p2)
        print(f"  Rp{res:<3}: V={r['objective']:.6f}  biaya=Rp{r['cost']:,}  {r['time_ms']:.0f} ms")

    print("\n== Kasus tepi")
    for b in (3000, 6000):
        p2 = Params(budget=b)
        r = solve_dp(items, limits, p2)
        print(f"  anggaran Rp{b:,}: " + ("layak, " + f"Rp{r['cost']:,}" if r["feasible"]
              else "TIDAK LAYAK (pesan jelas, bukan menu kosong)"))

    print("\n== Uji kinerja (data sintetis, 1 bahan/kelompok)")
    bench(prm)


def bench(prm, sizes=(50, 100, 150, 500)):
    rng = random.Random(0)
    for n in sizes:
        its, lim = [], {}
        groups = ["pokok", "hewani", "nabati", "sayur"]
        for k in range(n):
            g = groups[k % 4]
            cost = rng.randint(400, 6000); en = rng.uniform(10, 300); pr = rng.uniform(0.5, 14)
            it = Item(k, f"b{k}", g, cost, en, pr)
            it.c = math.ceil(cost / prm.cost_res); it.e = int(round(en)); it.p = int(round(pr * 10))
            its.append(it)
        lim = {g: (1, 1) for g in groups}
        t = min(solve_dp(its, lim, prm)["time_ms"] for _ in range(3))
        print(f"  n={n:<4}: DP {t:.1f} ms")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "dataset_mbg_final.csv")
