FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
# The data and models are built into the image, so the app starts ready to answer.
RUN python -c "import urllib.request as u; u.urlretrieve('https://cricsheet.org/downloads/ipl_json.zip', 'data/raw/ipl_json.zip')" \
 && python -m ingest.load && python -m ingest.check \
 && python -m models.train && python -m models.next_ball \
 && rm data/raw/ipl_json.zip
RUN useradd --create-home app && chown -R app data
USER app
RUN python -m rag.search
ENV BEHIND_PROXY=1
EXPOSE 8000
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
