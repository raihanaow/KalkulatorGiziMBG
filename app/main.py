"""
main.py  --  REST API (FastAPI) untuk sistem rekomendasi menu MBG berbasis Knapsack-DP.

Jalankan lokal :  uvicorn app.main:app --reload --port 8080
Dokumentasi    :  http://localhost:8080/docs   (Swagger)
Antarmuka demo :  http://localhost:8080/
"""
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from . import service

app = FastAPI(
    title="MBG Menu Optimizer (Knapsack DP)",
    version="1.0.0",
    description="Menyusun menu Makan Bergizi Gratis per porsi yang memaksimalkan nilai gizi "
                "dengan batas anggaran, memakai Multiple-Choice Knapsack + Dynamic Programming (eksak).",
)

STATIC = Path(__file__).resolve().parent / "static"


class MenuRequest(BaseModel):
    budget: int = Field(15000, ge=1000, le=100000, description="Anggaran bahan baku per porsi (Rp)")
    kabupaten_kota: str = Field(service.PROVINSI, description="Dipakai untuk harga beras per wilayah")
    usia: str = Field("sd_kelas_tinggi", description="Preset kebutuhan gizi, lihat /preset")
    alpha: float = Field(0.5, ge=0, le=1, description="Bobot energi; bobot protein = 1 - alpha")
    e_min: Optional[float] = Field(None, ge=0, description="Override batas energi minimum (kkal)")
    e_max: Optional[float] = Field(None, ge=0, le=3000, description="Override batas energi maksimum (kkal)")
    p_min: Optional[float] = Field(None, ge=0, description="Override protein minimum (g)")
    cost_res: int = Field(100, ge=1, le=1000, description="Resolusi biaya DP (Rp): 100 cepat, 1 paling presisi")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/kabkota")
def kabkota():
    return {"tanggal_harga_beras": service.rice_date(), "daftar": service.kabkota_list()}


@app.get("/preset")
def preset():
    return {"catatan": "Angka gizi adalah ASUMSI sementara; ganti dengan pedoman BGN/AKG.",
            "preset": service.PRESETS}


@app.get("/bahan")
def bahan():
    return service.list_bahan()


@app.post("/menu")
def menu(req: MenuRequest):
    try:
        return service.run_menu(req.model_dump())
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


@app.post("/evaluasi")
def evaluasi(req: MenuRequest):
    try:
        return service.run_evaluasi(req.model_dump())
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(STATIC / "index.html")
