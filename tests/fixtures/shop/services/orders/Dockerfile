FROM python:3.13-slim
RUN pip install --no-cache-dir "psycopg[binary]==3.3.*"
WORKDIR /app
COPY . .
CMD ["python", "app.py"]
