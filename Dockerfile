# rag-kitei-qa API (FastAPI) のコンテナ定義
# - ベース: python:3.12-slim(alpine は PyTorch のビルドで問題が起きやすいため不使用)
# - 埋め込みモデル(ruri-v3-310m)はビルド時に取得してイメージに含める
#   (起動時のネットワーク依存を排除し、再現性を担保するため)
# - APIキーは焼き込まない。実行時に環境変数 GEMINI_API_KEY で渡す
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/home/appuser/.cache/huggingface

WORKDIR /app

RUN useradd --create-home appuser

# 依存を先に入れる(コード変更で pip install が再実行されないようレイヤーを分離)
# torch は CPU 版を明示指定する。Linux で pip 既定の torch は CUDA 同梱で
# イメージが数GB大きくなるが、本アプリは device="cpu" 固定のため不要
COPY requirements.txt .
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu \
 && pip install --no-cache-dir -r requirements.txt

# モデル取得は USER 切替後に行う(root で取得後に chown -R すると
# 約1.2GBのキャッシュがレイヤーに複製されイメージが倍増するため)
USER appuser
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('cl-nagoya/ruri-v3-310m', device='cpu')"

COPY --chown=appuser:appuser src/ src/
COPY --chown=appuser:appuser data/index/ data/index/
COPY --chown=appuser:appuser api.py .

EXPOSE 8000
CMD ["uvicorn", "api:app", "--host", "0.0.0.0", "--port", "8000"]
