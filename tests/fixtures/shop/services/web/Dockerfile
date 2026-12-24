FROM python:3.13-slim
WORKDIR /app
COPY index.html .
RUN touch health
CMD ["python", "-m", "http.server", "3000"]
