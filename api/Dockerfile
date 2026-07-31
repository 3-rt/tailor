FROM python:3.12-slim
# pdflatex compiles the tailored resume. The template uses pdfTeX primitives (\pdfgentounicode,
# glyphtounicode) that give the PDF an ATS-readable text layer, so tectonic's XeTeX engine is not a
# substitute. This layer is roughly 700MB and is deliberately first so it caches.
RUN apt-get update && apt-get install -y --no-install-recommends \
      texlive-latex-recommended texlive-latex-extra texlive-fonts-recommended \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /srv/api
RUN pip install --no-cache-dir uv
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
ENV PATH="/srv/api/.venv/bin:$PATH"
COPY . .
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
