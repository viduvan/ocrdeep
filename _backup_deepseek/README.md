# Backup: DeepSeek-OCR Engine

Backup date: 2026-07-06
Reason: Chuyển đổi sang olmOCR-2-7B-FP8

## Files backed up
- `vllm_service.py` — vLLM streaming OCR service (DeepSeek format)
- `config.py` — model config, prompts, image size
- `file_handler.py` — PyMuPDF PDF rendering
- `Dockerfile.vllm-model` — Docker build cho DeepSeek-OCR model
- `docker-compose.yml` — vLLM service config

## Rollback
```bash
cp _backup_deepseek/vllm_service.py src/
cp _backup_deepseek/config.py src/
cp _backup_deepseek/file_handler.py src/
cp _backup_deepseek/Dockerfile.vllm-model .
cp _backup_deepseek/docker-compose.yml .
docker compose build && docker compose up -d
```
