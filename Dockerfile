FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV ZIA_DATA=/data ZIA_HOST=0.0.0.0
EXPOSE 8000
CMD ["sh","-c","python manage.py demo && python manage.py run --host 0.0.0.0 --port ${PORT:-8000}"]
