FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

COPY requirements.txt .
RUN pip install --no-cache-dir --default-timeout=120 -r requirements.txt

# The dashboard reads incident records and serves the AI pipeline's output.
# Copy the project modules needed by the dashboard and its local demo workflow.
COPY . .

EXPOSE 10000

CMD ["python", "dashboard/server.py"]
