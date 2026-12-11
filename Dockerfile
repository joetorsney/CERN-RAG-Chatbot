FROM python:3.12
WORKDIR /app

COPY requirements/base.txt requirements/api.txt requirements/
RUN pip install --no-cache-dir -r requirements/api.txt

COPY app ./app
COPY database ./database
COPY embeddings ./embeddings

EXPOSE 8000
CMD ["uvicorn", "app.app:app", "--host", "0.0.0.0", "--port", "8000"]
