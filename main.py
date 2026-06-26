import os
import json
import time
import hashlib
import base64
import asyncio
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import Optional
import httpx
import websockets

app = FastAPI(title="FreeGen API", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

SIGNER_URL = "https://prompt-signer.freegen.app"
GENERATOR_URL = "https://image-generator.freegen.app"
WEBSOCKET_URL = "wss://websocket-bridge.freegen.app/ws"
VALID_RATIOS = ["1:1", "4:3", "3:4", "16:9", "9:16"]


class GenerateRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=2000, description="Descripción de la imagen")
    ratio: str = Field(default="4:3", description="Aspect ratio")
    image_data: Optional[str] = Field(default=None, description="Base64 data URL de imagen para img2img")


def create_ws_auth(job_id: str) -> str:
    ts = int(time.time())
    msg = f"{job_id}{ts}"
    h = hashlib.sha256(msg.encode()).hexdigest()
    return base64.b64encode(h.encode()).decode()[:20] + f":{ts}"


async def wait_for_result(job_id: str, timeout: int = 120) -> str:
    auth = create_ws_auth(job_id)
    async with websockets.connect(WEBSOCKET_URL) as ws:
        await ws.send(json.dumps({"type": "subscribe", "job_id": job_id, "auth": auth}))
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                raw = await asyncio.wait_for(ws.recv(), timeout=5)
                msg = json.loads(raw)
                if msg.get("type") == "result":
                    return msg["image_data"]
                if msg.get("type") == "error":
                    raise Exception(msg.get("message", "Error en generación"))
            except asyncio.TimeoutError:
                continue
    raise TimeoutError("WebSocket timeout")


@app.get("/")
def root():
    return {
        "name": "FreeGen API",
        "version": "1.0.0",
        "endpoints": {
            "POST /generate": "Generar imagen",
            "GET /ratios": "Aspect ratios",
            "GET /health": "Health check",
        },
    }


@app.get("/health")
def health():
    return {"status": "ok", "ts": time.time()}


@app.get("/ratios")
def ratios():
    return {"ratios": VALID_RATIOS}


@app.post("/generate")
async def generate(req: GenerateRequest):
    if req.ratio not in VALID_RATIOS:
        raise HTTPException(400, f"Ratio inválido. Usa: {', '.join(VALID_RATIOS)}")

    async with httpx.AsyncClient(timeout=30) as client:
        signer = await client.post(SIGNER_URL, json={"prompt": req.prompt})
        if signer.status_code == 429:
            raise HTTPException(429, "Demasiadas solicitudes, espera un momento")
        if signer.status_code != 200:
            raise HTTPException(502, f"Signer error: {signer.status_code}")
        ts, sig = signer.json()["ts"], signer.json()["sig"]

        body = {"prompt": req.prompt, "ts": ts, "sig": sig, "ratio_id": req.ratio}
        if req.image_data:
            body["image_data"] = req.image_data

        gen = await client.post(GENERATOR_URL, json=body)
        if gen.status_code == 429:
            raise HTTPException(429, "Demasiadas solicitudes")
        if gen.status_code != 200:
            data = gen.json() if gen.headers.get("content-type", "").startswith("application/json") else {}
            raise HTTPException(gen.status_code, data.get("error", "Error del generador"))

        data = gen.json()

    if data.get("job_id"):
        try:
            image_url = await wait_for_result(data["job_id"])
        except TimeoutError:
            raise HTTPException(504, "Tiempo de espera agotado")
        return {"success": True, "image_url": image_url, "prompt": req.prompt, "ratio": req.ratio}

    if data.get("image_data_url"):
        return {"success": True, "image_url": data["image_data_url"], "prompt": req.prompt, "ratio": req.ratio}

    raise HTTPException(500, "No se obtuvo imagen")
