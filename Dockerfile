FROM python:3.10

RUN apt-get update && apt-get install -y \
    default-mysql-client \
    && rm -rf /var/lib/apt/lists/*
    
RUN pip install --no-cache-dir mysql-connector-python paho-mqtt

WORKDIR /app
COPY . .
RUN pip install --no-cache-dir -r requirements.txt
EXPOSE 1883
EXPOSE 5000
# CMD ["python", "server2.py", "gunicorn -w 4 server2:app"]
CMD ["python", "server2.py"]
