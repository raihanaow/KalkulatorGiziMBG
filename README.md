# Optimasi Menu MBG – Knapsack Dynamic Programming

Purwarupa sistem penyusun menu Makan Bergizi Gratis (MBG) per porsi. Memaksimalkan nilai gizi
(energi + protein) dengan batas anggaran bahan baku, memakai **Multiple-Choice Knapsack + DP bottom-up**
(solusi eksak). Dibungkus REST API (FastAPI), antarmuka web, dan Docker.

## Struktur

```
app/
  mckp.py        algoritma: DP, brute force, MILP, greedy, acak
  service.py     data, harga beras per kab/kota, format hasil
  main.py        REST API (FastAPI)
  static/index.html   antarmuka demo (3 panel)
data/
  dataset_mbg_final.csv          21 bahan (gizi per porsi + harga 23 Nov 2026)
  harga_beras_kabkota_jatim.csv  harga beras 39 kab/kota
tests/test_core.py   21 uji otomatis
Dockerfile, requirements*.txt
```

## Menjalankan

**Lokal**
```bash
pip install -r requirements.txt
uvicorn app.main:app --port 8080
# buka http://localhost:8080  (UI)   dan   http://localhost:8080/docs  (Swagger)
```

**Docker** (juga jalan di Google Cloud Shell; pakai Web Preview port 8080)
```bash
docker build -t mbg-knapsack .
docker run --rm -p 8080:8080 mbg-knapsack
```

**Uji otomatis**
```bash
pip install -r requirements-dev.txt
python -m unittest discover -s tests -v      # atau: pytest -v
python -m app.mckp data/dataset_mbg_final.csv   # laporan perbandingan + benchmark
```

## Endpoint

| Method | Path | Fungsi |
|---|---|---|
| GET | `/` | Antarmuka demo |
| GET | `/health` | Cek hidup |
| GET | `/kabkota` | Daftar 39 kab/kota |
| GET | `/preset` | Preset kebutuhan gizi per usia |
| GET | `/bahan` | Semua bahan + status verifikasi |
| POST | `/menu` | Menu optimal (DP) |
| POST | `/evaluasi` | DP vs brute force vs greedy vs acak |

```bash
curl -X POST localhost:8080/menu -H 'Content-Type: application/json' \
  -d '{"budget":15000,"kabupaten_kota":"Kota Surabaya","usia":"sd_kelas_tinggi","alpha":0.5}'
```

Parameter opsional: `e_min`, `e_max`, `p_min` (override preset), `cost_res` (resolusi biaya DP, Rp).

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
