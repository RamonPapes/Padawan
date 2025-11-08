import mysql.connector
import paho.mqtt.client as mqtt
import logging
import time
import json

logging.basicConfig(filename='/app/logs/log.txt', level=logging.INFO)

db_config = {
    "host": "mysql",
    "user": "root",
    "password": "root",
    "database": "access_control"
}

def get_db_connection():
    return mysql.connector.connect(**db_config)

def check_access(rfid):
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)
    query = "SELECT has_access FROM users WHERE rfid = %s"
    cursor.execute(query, (rfid,))
    result = cursor.fetchone()
    connection.close()
    return result['has_access'] if result else False

def on_message(client, userdata, msg):
    rfid = msg.payload.decode()
    logging.info(rfid)
    logging.info(rfid)
    if check_access(rfid):
        logging.info(f"Acesso permitido para o cartão: {rfid}")
    else:
        logging.info(f"Acesso negado para o cartão: {rfid}")

def on_connect(client, userdata, flags, rc):
    if rc == 0:
        logging.info("Conectado ao broker MQTT com sucesso!")
        logging.info("Conectado")
        client.subscribe("acess/card")
        logging.info("Inscrito no tópico: access/card")
    else:
        logging.info(f"Falha na conexão. Código de retorno: {rc}")

time.sleep(5)
mqtt_client = mqtt.Client()
mqtt_client.on_message = on_message
mqtt_client.on_connect = on_connect
mqtt_client.connect("mqtt_broker", 1883, 60)
mqtt_client.subscribe("access/card")

if __name__ == "__main__":
    mqtt_client.loop_forever()
