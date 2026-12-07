# Optimasi Menu MBG – Knapsack Dynamic Programming

Purwarupa sistem penyusun menu Makan Bergizi Gratis (MBG) per porsi. Memaksimalkan nilai gizi
(energi + protein) dengan batas anggaran bahan baku, memakai **Multiple-Choice Knapsack + DP bottom-up**
(solusi eksak). Antarmukanya dibuat dengan **Streamlit** dan seluruh logika ditulis dalam Python.

## Struktur

```
streamlit_app.py     antarmuka web (Streamlit), 3 tab: menu optimal, evaluasi, data bahan
app/
  mckp.py            algoritma: DP, brute force, MILP, greedy, acak
  service.py         data, harga beras per kab/kota, format hasil
data/
  dataset_mbg_final.csv          21 bahan (gizi per porsi + harga 23 Nov 2026)
  harga_beras_kabkota_jatim.csv  harga beras 39 kab/kota
tests/test_core.py   21 uji otomatis
Dockerfile, requirements*.txt
```

`streamlit_app.py` memanggil fungsi di `app/service.py` secara langsung, tanpa lapisan API.

## Menjalankan

**Lokal / GitHub Codespaces**
```bash
pip install -r requirements.txt
streamlit run streamlit_app.py
# buka http://localhost:8501
```

**Docker**
```bash
docker build -t mbg-knapsack .
docker run --rm -p 8080:8080 mbg-knapsack
# buka http://localhost:8080
```

**Uji otomatis**
```bash
pip install -r requirements-dev.txt
python -m unittest discover -s tests -v      # atau: pytest -v
python -m app.mckp data/dataset_mbg_final.csv   # laporan perbandingan + benchmark
```

Catatan: 4 dari 21 uji (uji lapisan API) otomatis dilewati karena FastAPI sudah tidak dipakai.

## Fitur antarmuka

| Bagian | Fungsi |
|---|---|
| Sidebar | Anggaran per porsi, kab/kota (harga beras), kelompok usia, bobot energi α, dan override batas gizi |
| Tab **Menu optimal** | Menu hasil DP, total biaya, energi, protein, nilai gizi, status pemenuhan, dan peringatan data |
| Tab **Evaluasi metode** | Perbandingan DP vs brute force vs greedy vs acak, beserta grafik nilai gizi |
| Tab **Data bahan** | Seluruh bahan beserta status verifikasi gizi dan harga |

Parameter lanjutan di sidebar: `e_min`, `e_max`, `p_min` (override preset) dan resolusi biaya DP (Rp).

## Deploy ke Streamlit Community Cloud

1. Pastikan repo ini publik di GitHub dan `requirements.txt` berisi `pandas`, `numpy`, `streamlit`.
2. Buka [share.streamlit.io](https://share.streamlit.io), masuk dengan akun GitHub, lalu klik **Create app**.
3. Pilih repo, branch `main`, dan file utama `streamlit_app.py`, lalu klik **Deploy**.

## Catatan desain

- **DP**: `DP[g][c][e] = protein maksimum`. Dimensi protein dibuang dari state karena untuk biaya dan energi yang
  sama, protein lebih besar selalu lebih baik (nilai naik, syarat P_min lebih mudah). Tetap eksak, tabel jauh lebih kecil.
- **Diskretisasi**: biaya `ceil(Rp/100)` (tidak pernah melebihi anggaran), energi 1 kkal, protein 0,1 g.
  Semua metode pembanding memakai angka diskret yang sama agar nilai tujuan bisa dibandingkan persis.
- **Tie-break**: biaya terendah, lalu opsi pertama sesuai urutan data (deterministik).
- **Harga per wilayah**: hanya beras (data kab/kota hanya ada untuk beras). Bahan lain memakai harga provinsi.

## Yang WAJIB dicek sebelum dipakai di laporan

1. **Gizi 11 bahan baru** (`status_gizi = PERLU_VERIFIKASI` di CSV) berasal dari ingatan, bukan dari tabel TKPI. Cocokkan.
2. **Target gizi** (`PRESETS` di `app/service.py`) adalah ASUMSI. Ganti dengan pedoman BGN / Permenkes 28/2019.
3. **Harga tempe dan tahu** adalah proxy (kedelai lokal × 1,5).
4. **Buah** belum tercakup (tidak ada data harga).
5. Anggaran Rp15.000 belum menjadi pembatas utama pada data sekarang (menu optimal ±Rp8.800).
   Batas energi maksimum yang menahan nilai gizi. Laporkan apa adanya.