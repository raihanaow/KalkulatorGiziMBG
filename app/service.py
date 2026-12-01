"""
service.py  --  logika aplikasi (tanpa FastAPI), supaya mudah diuji.

Tugas: memuat data, menerapkan harga beras per kab/kota, menjalankan solver, merapikan hasil.
"""
import math
from functools import lru_cache
from pathlib import Path

import pandas as pd

from . import mckp
from .mckp import Params

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
PROVINSI = "Provinsi Jawa Timur"

# !! SEMUA ANGKA DI BAWAH ADALAH ASUMSI SEMENTARA. Ganti dengan pedoman BGN / Permenkes 28/2019. !!
PRESETS = {
    "sd_kelas_tinggi": dict(label="SD kelas 4-6", e_min=500, e_max=700, p_min=18, e_target=600, p_target=20),
    "sd_kelas_rendah": dict(label="SD kelas 1-3", e_min=400, e_max=600, p_min=14, e_target=500, p_target=16),
    "smp": dict(label="SMP", e_min=600, e_max=800, p_min=22, e_target=700, p_target=25),
}

# bahan yang harganya bervariasi antar kab/kota (hanya beras yang datanya tersedia)
RICE_ITEMS = {"Beras medium": "beras medium", "Beras premium": "beras premium"}


# ----------------------------------------------------------------------------- data
@lru_cache(maxsize=1)
def _base() -> pd.DataFrame:
    return pd.read_csv(DATA_DIR / "dataset_mbg_final.csv")


@lru_cache(maxsize=1)
def _rice() -> pd.DataFrame:
    r = pd.read_csv(DATA_DIR / "harga_beras_kabkota_jatim.csv")
    return r[r["tanggal"] == r["tanggal"].max()].copy()


def kabkota_list():
    names = sorted(set(_rice()["kabupaten_kota"]) - {PROVINSI})
    return [PROVINSI] + names


def rice_date() -> str:
    return str(_rice()["tanggal"].iloc[0])


def regional_dataset(kab: str) -> pd.DataFrame:
    """Dataset bahan dengan harga beras sesuai kab/kota. Bahan lain memakai harga provinsi."""
    df = _base().copy()
    if not kab or kab == PROVINSI:
        return df
    sub = _rice()[_rice()["kabupaten_kota"] == kab]
    if sub.empty:
        raise ValueError(f"Kab/kota '{kab}' tidak ditemukan. Lihat daftar di /kabkota.")
    price = {b.lower(): h for b, h in zip(sub["bahan"], sub["harga_rp"])}
    for nama, key in RICE_ITEMS.items():
        mask = df["nama_bahan"] == nama
        df.loc[mask, "harga_per_kg"] = price[key]
        beli = df.loc[mask, "portion_g"] * 100 / df.loc[mask, "bdd_persen"]
        df.loc[mask, "unit_cost"] = [math.ceil(price[key] / 1000 * b - 1e-9) for b in beli]
        df.loc[mask, "tanggal_harga"] = rice_date()
        df.loc[mask, "status_harga"] = "siskaperbapo_kabkota"
    return df


def list_bahan():
    return _base()[["bahan_id", "nama_bahan", "group_id", "portion_g", "energy_kcal", "protein_g",
                    "unit_cost", "status_gizi", "status_harga"]].to_dict(orient="records")


# ----------------------------------------------------------------------------- parameter
def build_params(req: dict) -> Params:
    usia = req.get("usia", "sd_kelas_tinggi")
    if usia not in PRESETS:
        raise ValueError(f"Kelompok usia '{usia}' tidak dikenal. Pilihan: {', '.join(PRESETS)}")
    pr = dict(PRESETS[usia])
    pr.pop("label")
    for k in ("e_min", "e_max", "p_min"):
        if req.get(k) is not None:
            pr[k] = req[k]
    alpha = float(req.get("alpha", 0.5))
    prm = Params(budget=int(req.get("budget", 15000)), alpha=alpha, beta=round(1 - alpha, 6),
                 cost_res=int(req.get("cost_res", 100)), **pr)
    if prm.e_min > prm.e_max:
        raise ValueError("e_min tidak boleh lebih besar dari e_max.")
    return prm


def _prepare(req: dict):
    prm = build_params(req)
    df = regional_dataset(req.get("kabupaten_kota", PROVINSI))
    valid = df.dropna(subset=["unit_cost"]).reset_index(drop=True)   # urutan sama dengan mckp.load_items
    items, limits = mckp.load_items(df, prm)
    return prm, valid, items, limits


# ----------------------------------------------------------------------------- format hasil
def _menu_rows(sel, valid):
    rows = []
    for i in sorted(sel, key=lambda i: valid.loc[i, "group_id"]):
        r = valid.loc[i]
        rows.append(dict(
            kelompok=r["group_id"], nama=r["nama_bahan"], porsi_g=int(r["portion_g"]),
            beli_g=round(float(r["portion_g"]) * 100 / float(r["bdd_persen"]), 1),
            biaya=int(r["unit_cost"]), energi_kkal=float(r["energy_kcal"]), protein_g=float(r["protein_g"]),
            status_gizi=r["status_gizi"], status_harga=r["status_harga"]))
    return rows


def _summary(res, valid, prm):
    """Ringkasan satu hasil solver (dipakai /menu dan /evaluasi)."""
    out = dict(metode=res["method"], layak=bool(res["feasible"]), waktu_ms=round(res.get("time_ms") or 0, 2))
    if not res["feasible"]:
        return out
    out.update(
        bahan=[valid.loc[i, "nama_bahan"] for i in res["sel"]],
        total_biaya=res["cost"], sisa_anggaran=res["sisa"],
        total_energi_kkal=res["energy"], total_protein_g=res["protein"],
        nilai_gizi=round(res["objective"], 6) if res.get("objective") is not None else None)
    return out


# ----------------------------------------------------------------------------- endpoint logic
def run_menu(req: dict) -> dict:
    prm, valid, items, limits = _prepare(req)
    res = mckp.solve_dp(items, limits, prm)
    base = dict(parameter=dict(
        anggaran=prm.budget, kabupaten_kota=req.get("kabupaten_kota", PROVINSI),
        usia=req.get("usia", "sd_kelas_tinggi"), alpha=prm.alpha, beta=prm.beta,
        energi_min=prm.e_min, energi_maks=prm.e_max, protein_min=prm.p_min, resolusi_biaya=prm.cost_res))
    if not res["feasible"]:
        base.update(status="tidak_layak", waktu_ms=round(res["time_ms"], 2), menu=[],
                    pesan="Belum ada kombinasi menu yang memenuhi anggaran dan batas gizi. "
                          "Naikkan anggaran atau longgarkan batas gizi.")
        return base

    menu = _menu_rows(res["sel"], valid)
    peringatan = []
    if any(m["status_gizi"] != "TKPI_terverifikasi" for m in menu):
        peringatan.append("Sebagian nilai gizi bahan terpilih belum diverifikasi ke TKPI 2017.")
    if any(str(m["status_harga"]).startswith("proxy") for m in menu):
        peringatan.append("Sebagian harga bahan terpilih adalah perkiraan (proxy), bukan harga pasar.")
    if res["sisa"] > 0.25 * prm.budget:
        peringatan.append("Anggaran bukan pembatas utama pada skenario ini: sisa lebih dari 25%. "
                          "Batas energi maksimum yang menahan nilai gizi.")
    base.update(
        status="layak", waktu_ms=round(res["time_ms"], 2), menu=menu,
        total_biaya=res["cost"], sisa_anggaran=res["sisa"],
        total_energi_kkal=res["energy"], total_protein_g=res["protein"],
        nilai_gizi=round(res["objective"], 6),
        pemenuhan=dict(
            anggaran_ok=res["cost"] <= prm.budget,
            energi_ok=prm.e_min <= res["energy"] <= prm.e_max,
            protein_ok=res["protein"] >= prm.p_min,
            energi_persen_target=round(res["energy"] / prm.e_target * 100, 1),
            protein_persen_target=round(res["protein"] / prm.p_target * 100, 1)),
        peringatan=peringatan)
    return base


def run_evaluasi(req: dict) -> dict:
    prm, valid, items, limits = _prepare(req)
    dp = mckp.solve_dp(items, limits, prm)
    bf = mckp.solve_bruteforce(items, limits, prm)
    gr = mckp.solve_greedy(items, limits, prm)
    rd = mckp.solve_random(items, limits, prm)

    metode = [_summary(dp, valid, prm), _summary(bf, valid, prm), _summary(gr, valid, prm)]
    rnd = dict(metode="Acak (rata-rata menu layak)", layak=rd["objective"] is not None,
               nilai_gizi=round(rd["objective"], 6) if rd["objective"] is not None else None,
               nilai_gizi_terbaik=round(rd["objective_best"], 6) if rd["objective"] is not None else None,
               persen_undian_layak=round(rd["feasible_rate"] * 100, 1))
    metode.append(rnd)

    out = dict(metode=metode, dp_sama_dengan_bruteforce=None, selisih_vs_greedy_persen=None,
               selisih_vs_acak_persen=None)
    if dp["feasible"] and bf["feasible"]:
        out["dp_sama_dengan_bruteforce"] = abs(dp["objective"] - bf["objective"]) < 1e-9
    if dp["feasible"] and gr["feasible"]:
        out["selisih_vs_greedy_persen"] = round((dp["objective"] - gr["objective"]) / dp["objective"] * 100, 2)
    if dp["feasible"] and rnd["layak"]:
        out["selisih_vs_acak_persen"] = round((dp["objective"] - rd["objective"]) / dp["objective"] * 100, 2)
    return out
