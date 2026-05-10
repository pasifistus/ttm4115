from stmpy import Driver, Machine
import paho.mqtt.client as mqtt
from threading import Thread
import json


class QuizLogic:
    def __init__(self):
        self.mqtt_client = None

    def on_init(self):
        print("Quiz System Ready. Waiting for 'start' message...")

    def on_start_quiz(self):
        print("Quiz Started! 20 seconds on the clock.")
        self.stm.start_timer("timeout", 20000)
        self.mqtt_client.publish("quiz/status", "Timer Started: 20s")

    def handle_buzzer(self, mqtt_data):
        user = mqtt_data.payload.decode("utf-8")
        print(f"Buzzer pressed by: {user}")
        self.stm.stop_timer("timeout")
        self.mqtt_client.publish("quiz/status", f"STOP! {user} buzzed first!")

    def handle_timeout(self):
        print("Time is up!")
        self.mqtt_client.publish("quiz/status", "TIME UP! No one buzzed.")


# --- Transitions ---
t0 = {"source": "initial", "target": "idle", "effect": "on_init"}
t1 = {"trigger": "start",   "source": "idle",   "target": "active", "effect": "on_start_quiz"}
t2 = {"trigger": "buzzer",  "source": "active", "target": "locked", "effect": "handle_buzzer(*)"}
t3 = {"trigger": "timeout", "source": "active", "target": "idle",   "effect": "handle_timeout"}
t4 = {"trigger": "reset",   "source": "locked", "target": "idle"}
t5 = {"trigger": "reset",   "source": "active", "target": "idle"}


# --- MQTT Wrapper ---
class QuizMQTT:
    def __init__(self, driver):
        self.driver = driver
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION1)
        self.client.on_connect = self.on_connect
        self.client.on_message = self.on_message

    def on_connect(self, client, userdata, flags, rc):
        print("Connected to Broker")
        self.client.subscribe("quiz/control")
        self.client.subscribe("quiz/buzzer")

    def on_message(self, client, userdata, msg):
        payload = msg.payload.decode("utf-8")
        
        try:
            data = json.loads(payload)
            payload_text = data.get("msg", payload) # Use 'msg' key or whole string
        except json.JSONDecodeError:
            payload_text = payload # It's just a plain string
            
        print(f"Topic: {msg.topic} | Content: {payload_text}")

        if msg.topic == "quiz/control":
            if payload_text == "start":
                self.driver.send("start", "quiz_machine")
            elif payload_text == "reset":
                self.driver.send("reset", "quiz_machine")
        elif msg.topic == "quiz/buzzer":
            self.driver.send("buzzer", "quiz_machine", args=[msg])

    def start(self, broker, port):
        self.client.connect(broker, port)
        Thread(target=self.client.loop_forever, daemon=True).start()


# --- Orchestration ---
if __name__ == "__main__":
    broker, port = 'broker.hivemq.com', 1883

    logic = QuizLogic()
    machine = Machine(transitions=[t0, t1, t2, t3, t4, t5], obj=logic, name="quiz_machine")
    logic.stm = machine

    driver = Driver()
    driver.add_machine(machine)

    my_mqtt = QuizMQTT(driver)
    logic.mqtt_client = my_mqtt.client

    driver.start()
    my_mqtt.start(broker, port)