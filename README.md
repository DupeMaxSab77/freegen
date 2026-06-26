# FreeGen API

API para generar imágenes con IA usando FreeGen.app. Escrita en Python con FastAPI.

## Ejecutar

```bash
pip install -r requirements.txt
uvicorn main:app --reload
```

## Docker

```bash
docker build -t freegen-api .
docker run -p 8000:8000 freegen-api
```

## Uso

```bash
curl -X POST http://localhost:8000/generate \
  -H "Content-Type: application/json" \
  -d '{"prompt": "un gato astronauta en la luna", "ratio": "16:9"}'
```

## Endpoints

| Método | Ruta | Descripción |
|--------|------|-------------|
| GET | `/` | Info |
| GET | `/health` | Health check |
| GET | `/ratios` | Ratios disponibles |
| POST | `/generate` | Generar imagen |

## POST /generate

```json
{
  "prompt": "string (requerido, max 2000)",
  "ratio": "1:1 | 4:3 | 3:4 | 16:9 | 9:16",
  "image_data": "data:image/jpeg;base64,... (opcional, para img2img)"
}
```
