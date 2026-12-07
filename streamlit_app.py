"""
streamlit_app.py  --  Antarmuka Streamlit untuk Optimasi Menu MBG (Knapsack DP).

Memanggil app/service.py LANGSUNG (tanpa FastAPI / HTTP), jadi cukup Python.

Jalankan dari folder project (yang berisi folder app/ dan data/):
    pip install streamlit
    streamlit run streamlit_app.py
"""
import pandas as pd
import streamlit as st

from app import service

st.set_page_config(page_title="Optimasi Menu MBG", page_icon="🍱", layout="wide")


# ---------- cache data supaya tidak dibaca ulang tiap interaksi ----------
@st.cache_data
def get_kabkota():
    return service.kabkota_list(), service.rice_date()


@st.cache_data
def get_bahan():
    return pd.DataFrame(service.list_bahan())


@st.cache_data(show_spinner=False)
def hitung_menu(req: dict):
    return service.run_menu(req)


@st.cache_data(show_spinner=False)
def hitung_evaluasi(req: dict):
    return service.run_evaluasi(req)


def rp(x) -> str:
    return "Rp{:,.0f}".format(x).replace(",", ".")


# ---------- header ----------
st.title("🍱 Optimasi Menu Makan Bergizi Gratis")
st.caption("Multiple-Choice Knapsack + Dynamic Programming (solusi eksak) · per porsi")

kab_list, tgl_beras = get_kabkota()

# ---------- sidebar: parameter ----------
with st.sidebar:
    st.header("Parameter")
    budget = st.number_input("Anggaran bahan baku per porsi (Rp)", min_value=1000, max_value=100000,
                             value=15000, step=500)
    kab = st.selectbox("Kabupaten/Kota (harga beras)", kab_list,
                       index=kab_list.index("Kota Surabaya") if "Kota Surabaya" in kab_list else 0,
                       help=f"Harga beras per wilayah tanggal {tgl_beras}. Bahan lain memakai harga provinsi.")
    usia = st.selectbox("Kelompok usia", list(service.PRESETS),
                        format_func=lambda k: service.PRESETS[k]["label"])
    alpha = st.slider("Bobot energi (α)", 0.0, 1.0, 0.5, 0.1,
                      help="Bobot protein = 1 − α")
    st.caption(f"Bobot protein (β) = {1 - alpha:.1f}")

    with st.expander("Lanjutan (override batas gizi)"):
        pr = service.PRESETS[usia]
        e_min = st.number_input("Energi min (kkal)", 0.0, 3000.0, float(pr["e_min"]), 10.0)
        e_max = st.number_input("Energi maks (kkal)", 0.0, 3000.0, float(pr["e_max"]), 10.0)
        p_min = st.number_input("Protein min (g)", 0.0, 200.0, float(pr["p_min"]), 1.0)
        cost_res = st.select_slider("Resolusi biaya DP (Rp)", options=[1, 10, 50, 100, 500, 1000], value=100,
                                    help="100 cepat, 1 paling presisi")

req = dict(budget=int(budget), kabupaten_kota=kab, usia=usia, alpha=float(alpha),
           e_min=e_min, e_max=e_max, p_min=p_min, cost_res=int(cost_res))

tab_menu, tab_eval, tab_bahan = st.tabs(["Menu optimal", "Evaluasi metode", "Data bahan"])

# ---------- tab 1: menu optimal ----------
with tab_menu:
    try:
        hasil = hitung_menu(req)
    except ValueError as e:
        st.error(str(e))
        hasil = None

    if hasil and hasil["status"] == "tidak_layak":
        st.warning(hasil["pesan"])
    elif hasil:
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Total biaya", rp(hasil["total_biaya"]), f"sisa {rp(hasil['sisa_anggaran'])}", delta_color="off")
        c2.metric("Energi", f"{hasil['total_energi_kkal']:.1f} kkal",
                  f"{hasil['pemenuhan']['energi_persen_target']}% target", delta_color="off")
        c3.metric("Protein", f"{hasil['total_protein_g']:.1f} g",
                  f"{hasil['pemenuhan']['protein_persen_target']}% target", delta_color="off")
        c4.metric("Nilai gizi", f"{hasil['nilai_gizi']:.4f}", f"{hasil['waktu_ms']} ms", delta_color="off")

        df = pd.DataFrame(hasil["menu"]).rename(columns={
            "kelompok": "Kelompok", "nama": "Bahan", "porsi_g": "Porsi (g)", "beli_g": "Beli (g)",
            "biaya": "Biaya (Rp)", "energi_kkal": "Energi (kkal)", "protein_g": "Protein (g)",
            "status_gizi": "Status gizi", "status_harga": "Status harga"})
        st.dataframe(df, use_container_width=True, hide_index=True)

        p = hasil["pemenuhan"]
        st.write(
            f"{'✅' if p['anggaran_ok'] else '❌'} Anggaran　"
            f"{'✅' if p['energi_ok'] else '❌'} Energi ({hasil['parameter']['energi_min']:.0f}–"
            f"{hasil['parameter']['energi_maks']:.0f} kkal)　"
            f"{'✅' if p['protein_ok'] else '❌'} Protein (≥ {hasil['parameter']['protein_min']:.0f} g)")

        for w in hasil["peringatan"]:
            st.warning(w, icon="⚠️")

# ---------- tab 2: evaluasi ----------
with tab_eval:
    st.write("Bandingkan DP dengan brute force, greedy, dan pemilihan acak untuk parameter yang sama.")
    if st.button("Jalankan evaluasi", type="primary"):
        try:
            ev = hitung_evaluasi(req)
        except ValueError as e:
            st.error(str(e))
            ev = None
        if ev:
            rows = []
            for m in ev["metode"]:
                rows.append({
                    "Metode": m["metode"],
                    "Layak": "ya" if m.get("layak") else "tidak",
                    "Nilai gizi": m.get("nilai_gizi"),
                    "Biaya (Rp)": m.get("total_biaya"),
                    "Waktu (ms)": m.get("waktu_ms"),
                    "Bahan": ", ".join(m["bahan"]) if m.get("bahan") else "",
                })
            st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

            a, b, c = st.columns(3)
            a.metric("DP = Brute force?", {True: "Ya", False: "Tidak", None: "-"}[ev["dp_sama_dengan_bruteforce"]])
            b.metric("DP unggul vs Greedy", f"{ev['selisih_vs_greedy_persen']}%"
                     if ev["selisih_vs_greedy_persen"] is not None else "-")
            c.metric("DP unggul vs Acak", f"{ev['selisih_vs_acak_persen']}%"
                     if ev["selisih_vs_acak_persen"] is not None else "-")

            chart = pd.DataFrame(
                [(r["Metode"], r["Nilai gizi"]) for r in rows if r["Nilai gizi"] is not None],
                columns=["Metode", "Nilai gizi"]).set_index("Metode")
            st.bar_chart(chart)

# ---------- tab 3: data bahan ----------
with tab_bahan:
    st.write("Semua bahan yang dipakai solver. Bahan berstatus `PERLU_VERIFIKASI` belum dicocokkan dengan TKPI.")
    st.dataframe(get_bahan(), use_container_width=True, hide_index=True)
