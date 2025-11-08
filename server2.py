from flask import Flask, jsonify, request
from flask_cors import CORS
from threading import Thread
import mysql.connector
import paho.mqtt.client as mqtt
import logging
import json
import time

logging.basicConfig(filename='/app/logs/log.txt', level=logging.INFO)

db_config = {
    "host": "mysql",
    "user": "root",
    "password": "root",
    "database": "access_control"
}

app = Flask(__name__)
CORS(app)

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

def create_user(name, rfid):
    connection = get_db_connection()
    cursor = connection.cursor()
    try:
        query = "INSERT INTO users (name, rfid, has_access) VALUES (%s, %s, %s)"
        cursor.execute(query, (name, rfid, True))
        connection.commit()
        connection.close()
        return True
    except mysql.connector.Error as err:
        logging.error(f"Erro ao criar usuário: {err}")
        connection.close()
        return False
    
def log_authentication(rfid, access_granted):
    connection = get_db_connection()
    cursor = connection.cursor()

    try:
        cursor.execute("SELECT id FROM users WHERE rfid = %s", (rfid,))
        user = cursor.fetchone()

        if user:
            user_id = user[0]
            query = """
                INSERT INTO authentications (user_id, rfid, authentication_time, access_granted)
                VALUES (%s, %s, NOW(), %s)
            """
            cursor.execute(query, (user_id, rfid, access_granted))
            connection.commit()
        else:
            logging.warning(f"Usuário com RFID {rfid} não encontrado para autenticação.")
        
        connection.close()
        return True
    except mysql.connector.Error as err:
        logging.error(f"Erro ao registrar autenticação: {err}")
        connection.close()
        return False


def on_message(client, userdata, msg):
    try:
        payload = json.loads(msg.payload.decode())
        name = payload.get("name")
        rfid = payload.get("id-card")
        create = payload.get("create")

        # Verificar se a mensagem contém os campos necessários
        if not name or not rfid or create is None:
            raise ValueError("Campos faltando na mensagem.")

        logging.info(f"Mensagem recebida: {payload}")
        if create:
            logging.info("Soliuser_namecitação de criação de usuário.")
            if create_user(name, rfid):
                response = {"status": "1", "message": f"Usuário {name} criado com sucesso."}
            else:
                response = {"status": "0", "message": "Erro ao criar o usuário."}
        else:
            logging.info("Solicitação de autenticação.")
            connection = get_db_connection()
            cursor = connection.cursor(dictionary=True)

            try:
                query = "SELECT name FROM users WHERE rfid = %s"
                cursor.execute(query, (rfid,))
                user = cursor.fetchone()

                if user:
                    user_name = user["name"]
                    access_granted = check_access(rfid)

                    log_authentication(rfid, access_granted)

                    if access_granted:
                        response = {"status": "1", "message": f"Acesso permitido para o cartão: {rfid}"}
                    else:
                        response = {"status": "0", "message": f"Acesso negado para o cartão: {rfid}"}
                else:
                    response = {"status": "0", "message": f"Cartão {rfid} não encontrado no sistema."}
            except Exception as e:
                logging.error(f"Erro ao processar autenticação: {e}")
                response = {"status": "0", "message": "Erro ao autenticar."}
            finally:
                connection.close()
                
        logging.info(f"Resposta enviada: {response}")
        client.publish("topico2", json.dumps(response))

    except Exception as e:
        logging.error(f"Erro ao processar mensagem: {e}")
        response = {"status": "0", "message": "Formato de mensagem inválido."}
        client.publish("topico2", json.dumps(response))

def on_connect(client, userdata, flags, rc):
    if rc == 0:
        print("Conectado ao broker MQTT com sucesso!")
        logging.info("Conectado")
        client.subscribe("topico1")
        print("Inscrito no tópico: access/card/padawan/esp")
    else:
        print(f"Falha na conexão. Código de retorno: {rc}")

@app.route('/users', methods=['GET'])
def get_users():
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        query = "SELECT id, name, rfid, has_access FROM users"
        cursor.execute(query)
        users = cursor.fetchall()
        return jsonify({"status": "1", "users": users}), 200
    except Exception as e:
        logging.error(f"Erro ao buscar usuários: {e}")
        return jsonify({"status": "0", "message": "Erro ao buscar usuários"}), 500
    finally:
        connection.close()

@app.route('/authentications', methods=['GET'])
def get_authentications():
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        query = """
            SELECT a.id, u.name AS user_name, a.rfid, a.authentication_time, a.access_granted
            FROM authentications a
            INNER JOIN users u ON a.user_id = u.id
        """
        cursor.execute(query)
        authentications = cursor.fetchall()
        return jsonify({"status": "1", "authentications": authentications}), 200
    except Exception as e:
        logging.error(f"Erro ao buscar autenticações: {e}")
        return jsonify({"status": "0", "message": "Erro ao buscar autenticações"}), 500
    finally:
        connection.close()

@app.route('/users/<int:user_id>', methods=['PUT'])
def update_user(user_id):
    data = request.get_json()
    name = data.get('name')
    has_access = data.get('has_access')

    if not name or has_access is None:
        return jsonify({"status": "0", "message": "Nome e status de acesso são obrigatórios."}), 400

    connection = get_db_connection()
    cursor = connection.cursor()
    try:
        query = "UPDATE users SET name = %s, has_access = %s WHERE id = %s"
        cursor.execute(query, (name, has_access, user_id))
        connection.commit()
        updated_user = {'id': user_id, 'name': name, 'has_access': has_access}
        return jsonify(updated_user), 200  # Retorne os dados do usuário atualizado
    except Exception as e:
        logging.error(f"Erro ao atualizar usuário: {e}")
        return jsonify({"status": "0", "message": "Erro ao atualizar usuário."}), 500
    finally:
        connection.close()

@app.route('/users/<int:user_id>', methods=['DELETE'])
def delete_user(user_id):
    connection = get_db_connection()
    cursor = connection.cursor()
    try:
        query = "DELETE FROM users WHERE id = %s"
        cursor.execute(query, (user_id,))
        connection.commit()
        return jsonify({"status": "1", "message": f"Usuário {user_id} deletado com sucesso."}), 200
    except Exception as e:
        logging.error(f"Erro ao deletar usuário: {e}")
        return jsonify({"status": "0", "message": "Erro ao deletar usuário."}), 500
    finally:
        connection.close()

@app.route('/authentications/<int:auth_id>', methods=['DELETE'])
def delete_authentication(auth_id):
    connection = get_db_connection()
    cursor = connection.cursor()
    try:
        query = "DELETE FROM authentications WHERE id = %s"
        cursor.execute(query, (auth_id,))
        connection.commit()
        return jsonify({"status": "1", "message": f"Autenticação {auth_id} deletada com sucesso."}), 200
    except Exception as e:
        logging.error(f"Erro ao deletar autenticação: {e}")
        return jsonify({"status": "0", "message": "Erro ao deletar autenticação."}), 500
    finally:
        connection.close()

if __name__ == "__main__":
    time.sleep(3)
    mqtt_client = mqtt.Client()
    mqtt_client.on_connect = on_connect
    mqtt_client.on_message = on_message
    mqtt_client.connect("mqtt_broker", 1883, 60)
    Thread(target=mqtt_client.loop_forever).start()
    app.run(host="0.0.0.0", port=5000)
