FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir fastapi "uvicorn[standard]"
COPY dev_server/ /app/dev_server/
EXPOSE 8900
CMD ["uvicorn", "dev_server.app:app", "--host", "0.0.0.0", "--port", "8900"]
