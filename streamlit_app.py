"""
streamlit_app.py -- Antarmuka Streamlit untuk Optimasi Menu MBG (Knapsack DP).

Responsif untuk laptop dan ponsel. Memanggil app/service.py langsung (tanpa API).

Jalankan dari folder project (yang berisi folder app/ dan data/):
    pip install -r requirements.txt
    streamlit run streamlit_app.py
"""
from html import escape

import pandas as pd
import streamlit as st

from app import service

st.set_page_config(
    page_title="Optimasi Menu MBG",
    page_icon="🍱",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# ---------------------------------------------------------------- gaya (CSS)
# Warna memakai rgba transparan supaya tampil baik di mode terang maupun gelap.
# Grid "auto-fit/auto-fill" membuat kartu otomatis 1 kolom di HP, 2-4 kolom di laptop.
st.markdown(
    """
<style>
.block-container{padding-top:1.4rem;padding-bottom:3rem;max-width:1100px}
.kpi-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:.7rem;margin:.4rem 0 1rem}
.kpi{border:1px solid rgba(128,128,128,.28);background:rgba(128,128,128,.08);border-radius:14px;padding:.75rem 1rem}
.kpi .l{font-size:.78rem;opacity:.7}
.kpi .v{font-size:1.5rem;font-weight:700;line-height:1.3}
.kpi .s{font-size:.78rem;opacity:.7}
.item-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:.7rem;margin:.4rem 0 1rem}
.item{border:1px solid rgba(128,128,128,.28);border-left:5px solid var(--c,#888);
      background:rgba(128,128,128,.06);border-radius:12px;padding:.7rem .9rem}
.item .t{font-weight:700;font-size:1rem}
.item .g{font-size:.72rem;opacity:.65;text-transform:uppercase;letter-spacing:.04em}
.item .row{display:flex;justify-content:space-between;font-size:.86rem;padding-top:.15rem}
.item .row span:first-child{opacity:.7}
.badge{display:inline-block;padding:.05rem .5rem;border-radius:999px;font-size:.68rem;
       background:rgba(128,128,128,.2);margin-right:.3rem;margin-top:.35rem}
.badge.warn{background:rgba(255,170,0,.28)}
.badge.ok{background:rgba(40,180,90,.25)}
.chk{display:flex;flex-wrap:wrap;gap:.4rem .9rem;margin:.2rem 0 .8rem;font-size:.9rem}
@media (max-width:640px){
  .kpi .v{font-size:1.25rem}
  h1{font-size:1.6rem !important}
}
</style>
""",
    unsafe_allow_html=True,
)

GROUP_STYLE = {          # kelompok -> (emoji, warna)
    "pokok": ("🍚", "#e0a526"),
    "hewani": ("🍗", "#d9534f"),
    "nabati": ("🫘", "#8d6e63"),
    "sayur": ("🥬", "#3fa34d"),
}
DEFAULTS = {"budget": 15000, "usia": "sd_kelas_tinggi", "alpha": 0.5}


# ---------------------------------------------------------------- data (cache)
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


def kpi(label, value, sub=""):
    return (f'<div class="kpi"><div class="l">{escape(label)}</div>'
            f'<div class="v">{escape(value)}</div><div class="s">{escape(sub)}</div></div>')


def item_card(m):
    emoji, warna = GROUP_STYLE.get(m["kelompok"], ("🍽️", "#888"))
    gizi_ok = m["status_gizi"] == "TKPI_terverifikasi"
    badge = ('<span class="badge ok">gizi terverifikasi</span>' if gizi_ok
             else '<span class="badge warn">gizi perlu verifikasi</span>')
    return (
        f'<div class="item" style="--c:{warna}">'
        f'<div class="g">{emoji} {escape(m["kelompok"])}</div>'
        f'<div class="t">{escape(m["nama"])}</div>'
        f'<div class="row"><span>Porsi / beli</span><span>{m["porsi_g"]:g} g / {m["beli_g"]:g} g</span></div>'
        f'<div class="row"><span>Biaya</span><span>{rp(m["biaya"])}</span></div>'
        f'<div class="row"><span>Energi</span><span>{m["energi_kkal"]:.1f} kkal</span></div>'
        f'<div class="row"><span>Protein</span><span>{m["protein_g"]:.1f} g</span></div>'
        f'{badge}</div>'
    )


def reset_parameter():
    st.session_state["p_budget"] = DEFAULTS["budget"]
    st.session_state["p_usia"] = DEFAULTS["usia"]
    st.session_state["p_alpha"] = DEFAULTS["alpha"]
    st.session_state["p_kab"] = "Kota Surabaya"


# ---------------------------------------------------------------- header
st.title("🍱 Optimasi Menu Makan Bergizi Gratis")
st.caption("Menyusun menu per porsi yang paling bergizi dalam batas anggaran, "
           "memakai Knapsack + Dynamic Programming (solusi eksak).")

with st.expander("ℹ️ Cara memakai", expanded=False):
    st.markdown(
        "1. Atur **anggaran**, **wilayah**, dan **kelompok usia** di panel parameter.\n"
        "2. Menu optimal langsung dihitung ulang setiap kali parameter berubah.\n"
        "3. Buka tab **Evaluasi metode** untuk membandingkan DP dengan metode lain.\n"
        "4. Unduh hasilnya sebagai CSV bila perlu."
    )

kab_list, tgl_beras = get_kabkota()
if "p_kab" not in st.session_state:
    st.session_state["p_kab"] = "Kota Surabaya" if "Kota Surabaya" in kab_list else kab_list[0]

# ---------------------------------------------------------------- panel parameter
with st.container(border=True):
    top_l, top_r = st.columns([4, 1])
    top_l.subheader("⚙️ Parameter")
    top_r.button("↺ Reset", on_click=reset_parameter)

    c1, c2 = st.columns(2)
    with c1:
        budget = st.slider("Anggaran bahan baku per porsi", 5000, 30000, DEFAULTS["budget"], 500,
                           format="Rp%d", key="p_budget")
        usia = st.selectbox("Kelompok usia", list(service.PRESETS), key="p_usia",
                            format_func=lambda k: service.PRESETS[k]["label"])
    with c2:
        kab = st.selectbox("Kabupaten/Kota (harga beras)", kab_list, key="p_kab",
                           help=f"Harga beras per wilayah tanggal {tgl_beras}. "
                                "Bahan lain memakai harga provinsi.")
        alpha = st.slider("Prioritas gizi: protein ⟷ energi", 0.0, 1.0, DEFAULTS["alpha"], 0.1,
                          key="p_alpha",
                          help="α = bobot energi, protein = 1 − α. Geser ke kanan untuk memprioritaskan energi.")
        st.caption(f"Bobot energi (α) = {alpha:.1f} · bobot protein (β) = {1 - alpha:.1f}")

    with st.expander("Pengaturan lanjutan (batas gizi)"):
        pr = service.PRESETS[usia]
        a1, a2, a3, a4 = st.columns(4)
        e_min = a1.number_input("Energi min (kkal)", 0.0, 3000.0, float(pr["e_min"]), 10.0)
        e_max = a2.number_input("Energi maks (kkal)", 0.0, 3000.0, float(pr["e_max"]), 10.0)
        p_min = a3.number_input("Protein min (g)", 0.0, 200.0, float(pr["p_min"]), 1.0)
        cost_res = a4.select_slider("Resolusi biaya DP (Rp)", options=[1, 10, 50, 100, 500, 1000], value=100,
                                    help="Makin kecil makin presisi tetapi lebih lambat.")

req = dict(budget=int(budget), kabupaten_kota=kab, usia=usia, alpha=float(alpha),
           e_min=e_min, e_max=e_max, p_min=p_min, cost_res=int(cost_res))

tab_menu, tab_eval, tab_bahan = st.tabs(["🍽️ Menu optimal", "📊 Evaluasi metode", "🧾 Data bahan"])

# ---------------------------------------------------------------- tab 1: menu optimal
with tab_menu:
    hasil = None
    try:
        with st.spinner("Menghitung menu optimal..."):
            hasil = hitung_menu(req)
    except ValueError as e:
        st.error(str(e))

    if hasil and hasil["status"] == "tidak_layak":
        st.warning(f"😕 {hasil['pesan']}")
        st.info("Coba naikkan anggaran atau longgarkan batas gizi di pengaturan lanjutan.")
    elif hasil:
        p = hasil["pemenuhan"]
        par = hasil["parameter"]

        st.markdown(
            '<div class="kpi-grid">'
            + kpi("Total biaya", rp(hasil["total_biaya"]), f"sisa {rp(hasil['sisa_anggaran'])}")
            + kpi("Energi", f"{hasil['total_energi_kkal']:.1f} kkal", f"{p['energi_persen_target']}% dari target")
            + kpi("Protein", f"{hasil['total_protein_g']:.1f} g", f"{p['protein_persen_target']}% dari target")
            + kpi("Nilai gizi", f"{hasil['nilai_gizi']:.4f}", f"dihitung {hasil['waktu_ms']} ms")
            + "</div>",
            unsafe_allow_html=True,
        )

        def chk(ok, txt):
            return f"<span>{'✅' if ok else '❌'} {txt}</span>"

        st.markdown(
            '<div class="chk">'
            + chk(p["anggaran_ok"], "Anggaran")
            + chk(p["energi_ok"], f"Energi ({par['energi_min']:.0f}–{par['energi_maks']:.0f} kkal)")
            + chk(p["protein_ok"], f"Protein (≥ {par['protein_min']:.0f} g)")
            + "</div>",
            unsafe_allow_html=True,
        )

        st.progress(min(hasil["total_biaya"] / par["anggaran"], 1.0),
                    text=f"Anggaran terpakai: {rp(hasil['total_biaya'])} dari {rp(par['anggaran'])}")
        st.progress(min(p["energi_persen_target"] / 100, 1.0),
                    text=f"Energi: {p['energi_persen_target']}% dari batas minimum")
        st.progress(min(p["protein_persen_target"] / 100, 1.0),
                    text=f"Protein: {p['protein_persen_target']}% dari batas minimum")

        st.markdown(f"#### Menu terpilih ({len(hasil['menu'])} bahan)")
        st.markdown('<div class="item-grid">' + "".join(item_card(m) for m in hasil["menu"]) + "</div>",
                    unsafe_allow_html=True)

        df = pd.DataFrame(hasil["menu"]).rename(columns={
            "kelompok": "Kelompok", "nama": "Bahan", "porsi_g": "Porsi (g)", "beli_g": "Beli (g)",
            "biaya": "Biaya (Rp)", "energi_kkal": "Energi (kkal)", "protein_g": "Protein (g)",
            "status_gizi": "Status gizi", "status_harga": "Status harga"})
        with st.expander("Lihat sebagai tabel"):
            st.dataframe(df, width="stretch", hide_index=True)
        st.download_button("⬇️ Unduh menu (CSV)", df.to_csv(index=False).encode("utf-8-sig"),
                           file_name="menu_mbg.csv", mime="text/csv")

        if hasil["peringatan"]:
            with st.expander(f"⚠️ Catatan data ({len(hasil['peringatan'])})"):
                for w in hasil["peringatan"]:
                    st.warning(w)

# ---------------------------------------------------------------- tab 2: evaluasi
with tab_eval:
    st.write("Bandingkan DP dengan **brute force**, **greedy**, dan **pemilihan acak** "
             "untuk parameter yang sama.")
    if st.button("▶️ Jalankan perbandingan", type="primary"):
        st.session_state["ev_req"] = req

    if st.session_state.get("ev_req") == req:
        ev = None
        try:
            with st.spinner("Membandingkan metode..."):
                ev = hitung_evaluasi(req)
        except ValueError as e:
            st.error(str(e))

        if ev:
            same = ev["dp_sama_dengan_bruteforce"]
            g, a = ev["selisih_vs_greedy_persen"], ev["selisih_vs_acak_persen"]
            st.markdown(
                '<div class="kpi-grid">'
                + kpi("DP = Brute force?", {True: "Ya ✅", False: "Tidak ❌", None: "-"}[same],
                      "bukti DP eksak" if same else "")
                + kpi("DP unggul vs Greedy", f"{g}%" if g is not None else "-")
                + kpi("DP unggul vs Acak", f"{a}%" if a is not None else "-")
                + "</div>",
                unsafe_allow_html=True,
            )

            rows = [{
                "Metode": m["metode"],
                "Layak": "ya" if m.get("layak") else "tidak",
                "Nilai gizi": m.get("nilai_gizi"),
                "Biaya (Rp)": m.get("total_biaya"),
                "Waktu (ms)": m.get("waktu_ms"),
                "Bahan": ", ".join(m["bahan"]) if m.get("bahan") else "",
            } for m in ev["metode"]]
            tbl = pd.DataFrame(rows)

            chart = tbl.dropna(subset=["Nilai gizi"]).set_index("Metode")[["Nilai gizi"]]
            st.markdown("#### Nilai gizi tiap metode")
            st.bar_chart(chart)
            with st.expander("Lihat tabel lengkap"):
                st.dataframe(tbl, width="stretch", hide_index=True)
    else:
        st.info("Tekan tombol di atas untuk menjalankan perbandingan.")

# ---------------------------------------------------------------- tab 3: data bahan
with tab_bahan:
    bahan = get_bahan()
    st.write("Semua bahan yang dipakai solver. Bahan berstatus `PERLU_VERIFIKASI` belum dicocokkan dengan TKPI.")

    f1, f2 = st.columns([2, 1])
    cari = f1.text_input("Cari bahan", placeholder="mis. beras, ayam, bayam")
    kel = f2.multiselect("Kelompok", sorted(bahan["group_id"].unique()))

    tampil = bahan
    if cari:
        tampil = tampil[tampil["nama_bahan"].str.contains(cari, case=False, na=False)]
    if kel:
        tampil = tampil[tampil["group_id"].isin(kel)]

    st.caption(f"Menampilkan {len(tampil)} dari {len(bahan)} bahan")
    st.dataframe(tampil, width="stretch", hide_index=True)