import json
import logging
import os
import queue
import threading
import time

import paho.mqtt.client as mqtt


BROKER_HOST = os.getenv("MQTT_HOST", "127.0.0.1")
BROKER_PORT = 1883

VISION_TOPIC = "rad/vision/detections"
GRIPPER_COMMAND_TOPIC = "rad/gripper/command"
GRIPPER_EVENT_TOPIC = "rad/gripper/event"
GRIPPER_STATUS_TOPIC = "rad/gripper/status"

CONFIDENCE_THRESHOLD = 0.70

# Simulated robot workspace
WORKSPACE = {
    "x_min": 0.2,
    "x_max": 0.9,
    "y_min": -0.6,
    "y_max": 0.6,
    "z_min": 0.05,
    "z_max": 0.8,
}

# Set RAD_SIMULATE_MISSED_GRASP_ONCE=1 to test recovery.
SIMULATE_MISSED_GRASP_ONCE = (
    os.getenv("RAD_SIMULATE_MISSED_GRASP_ONCE", "0") == "1"
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)

logger = logging.getLogger("pick_place_node")


class PickPlaceNode:

    def __init__(self):
        self.client = mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
            client_id="rad_pick_place_node",
        )

        self.client.on_connect = self.on_connect
        self.client.on_message = self.on_message

        self.connected = threading.Event()
        self.stop_event = threading.Event()

        self.event_queue = queue.Queue()

        self.status_condition = threading.Condition()
        self.latest_status = None

        self.cycle_started = False
        self.cycle_lock = threading.Lock()

    def on_connect(
        self, client, userdata, flags, reason_code, properties
    ):
        if reason_code.is_failure:
            logger.error("MQTT connection failed: %s", reason_code)
            return

        logger.info("Connected to MQTT broker")

        client.subscribe(VISION_TOPIC, qos=1)
        client.subscribe(GRIPPER_EVENT_TOPIC, qos=1)
        client.subscribe(GRIPPER_STATUS_TOPIC, qos=1)

        logger.info("Subscribed to vision and gripper topics")
        self.connected.set()

    def on_message(self, client, userdata, message):
        try:
            payload = json.loads(message.payload.decode())

            if message.topic == VISION_TOPIC:
                self.handle_vision(payload)

            elif message.topic == GRIPPER_EVENT_TOPIC:
                self.event_queue.put(payload)

                logger.info(
                    "Gripper event received: %s",
                    payload.get("event"),
                )

            elif message.topic == GRIPPER_STATUS_TOPIC:
                status = payload.get("status", {})

                with self.status_condition:
                    self.latest_status = status
                    self.status_condition.notify_all()

        except (ValueError, TypeError, KeyError) as error:
            logger.error("Invalid MQTT message: %s", error)

    def is_valid_detection(self, detection):
        """Independently validate a vision detection."""

        if not detection.get("valid") or not detection.get("accepted"):
            return False

        confidence = detection.get("confidence", 0)

        if confidence < CONFIDENCE_THRESHOLD:
            return False

        position = (
            detection.get("base_pose", {})
            .get("position", [])
        )

        if len(position) != 3:
            return False

        x, y, z = position

        return (
            WORKSPACE["x_min"] <= x <= WORKSPACE["x_max"]
            and WORKSPACE["y_min"] <= y <= WORKSPACE["y_max"]
            and WORKSPACE["z_min"] <= z <= WORKSPACE["z_max"]
        )

    def handle_vision(self, payload):
        detections = payload.get("detections", [])

        valid_detections = [
            item for item in detections
            if self.is_valid_detection(item)
        ]

        if not valid_detections:
            logger.info("No valid object available for picking")
            return

        with self.cycle_lock:
            if self.cycle_started:
                return

            self.cycle_started = True

        selected = valid_detections[0]

        logger.info(
            "Selected object: %s",
            selected["id"],
        )

        worker = threading.Thread(
            target=self.execute_pick_place,
            args=(selected,),
            daemon=True,
        )

        worker.start()

    def move_to(self, name, position):
        """
        Simulated robot movement.

        This logs waypoints; it does not command a real UR5e.
        """

        logger.info(
            "Robot movement: %s -> %s",
            name,
            position,
        )

        time.sleep(0.5)

    def publish_gripper_command(self, command, object_detected=None):
        payload = {"command": command}

        if object_detected is not None:
            payload["object_detected"] = object_detected

        # Remove old events before issuing a new command.
        while True:
            try:
                self.event_queue.get_nowait()
            except queue.Empty:
                break

        info = self.client.publish(
            GRIPPER_COMMAND_TOPIC,
            json.dumps(payload),
            qos=1,
        )

        info.wait_for_publish()

        if info.rc != mqtt.MQTT_ERR_SUCCESS:
            raise RuntimeError("Could not publish gripper command")

        logger.info("Gripper command sent: %s", command)

    def wait_for_gripper_event(self, expected_events, timeout=8):
        deadline = time.monotonic() + timeout

        error_events = {
            "command_error",
            "command_rejected",
        }

        while time.monotonic() < deadline:
            remaining = deadline - time.monotonic()

            try:
                event = self.event_queue.get(timeout=remaining)
            except queue.Empty:
                break

            event_name = event.get("event")

            if event_name in error_events:
                raise RuntimeError(
                    f"Gripper error: {event}"
                )

            if event_name in expected_events:
                return event_name

        raise TimeoutError(
            f"Timed out waiting for gripper event: {expected_events}"
        )

    def wait_for_grip_status(self, expected, timeout=4):
        deadline = time.monotonic() + timeout

        with self.status_condition:
            while time.monotonic() < deadline:
                if self.latest_status is not None:
                    actual = self.latest_status.get("PartGripped")

                    if actual == expected:
                        return True

                remaining = deadline - time.monotonic()

                self.status_condition.wait(timeout=remaining)

        return False

    def command_open(self):
        self.publish_gripper_command("open")

        self.wait_for_gripper_event(
            {"gripper_opened"}
        )

        logger.info("Gripper is open")

    def command_close(self, object_detected):
        self.publish_gripper_command(
            "close",
            object_detected=object_detected,
        )

        result = self.wait_for_gripper_event(
            {"grasp_success", "missed_grasp"}
        )

        expected_status = result == "grasp_success"

        if not self.wait_for_grip_status(expected_status):
            raise RuntimeError(
                "Gripper event and status verification did not agree"
            )

        return result == "grasp_success"

    def execute_pick_place(self, detection):
        object_id = detection["id"]

        x, y, z = detection["base_pose"]["position"]

        grasp_position = [x, y, z]
        pre_grasp_position = [x, y, z + 0.15]
        lift_position = [x, y, z + 0.15]

        # Simulated place position
        place_position = [0.5, -0.3, 0.4]
        retreat_position = [0.5, -0.3, 0.55]

        try:
            logger.info("Starting pick-and-place for %s", object_id)

            # 1. Home
            self.move_to("Home", [0.4, 0.0, 0.5])

            # 2. Pre-Grasp
            self.move_to("Pre-Grasp", pre_grasp_position)

            # 3. Grasp
            self.move_to("Grasp", grasp_position)

            # 4. Close and retry once if necessary
            grasp_verified = False

            for attempt in range(2):

                logger.info(
                    "Grasp attempt %d of 2",
                    attempt + 1,
                )

                # Optional test: force the first grasp to fail.
                simulate_miss = (
                    SIMULATE_MISSED_GRASP_ONCE
                    and attempt == 0
                )

                object_detected = not simulate_miss

                # 5. Verify Grip
                success = self.command_close(object_detected)

                if success:
                    grasp_verified = True
                    logger.info("Grip verified successfully")
                    break

                logger.warning(
                    "Missed grasp detected. Empty lift prohibited."
                )

                # Reopen before retrying.
                self.command_open()

                if attempt == 0:
                    self.move_to(
                        "Retry Pre-Grasp",
                        pre_grasp_position,
                    )

                    self.move_to(
                        "Retry Grasp",
                        grasp_position,
                    )

            if not grasp_verified:
                logger.error(
                    "Pick aborted after two failed grasp attempts"
                )
                return

            # 6. Lift — only after successful grip verification
            self.move_to("Lift", lift_position)

            # 7. Place
            self.move_to("Place", place_position)

            # 8. Open
            self.command_open()

            # 9. Retreat
            self.move_to("Retreat", retreat_position)

            self.move_to("Home", [0.4, 0.0, 0.5])

            logger.info(
                "Pick-and-place completed for %s",
                object_id,
            )

        except Exception:
            logger.exception(
                "Pick-and-place failed for %s",
                object_id,
            )

    def run(self):
        try:
            logger.info("Starting pick-and-place controller")

            self.client.connect(
                BROKER_HOST,
                BROKER_PORT,
                keepalive=60,
            )

            self.client.loop_start()

            if not self.connected.wait(timeout=8):
                raise TimeoutError(
                    "Could not connect to MQTT broker"
                )

            logger.info("Waiting for valid vision detections...")

            self.stop_event.wait()

        except KeyboardInterrupt:
            logger.info("Shutdown requested")

        except Exception:
            logger.exception("Controller startup failed")

        finally:
            self.client.loop_stop()
            self.client.disconnect()
            logger.info("Pick-and-place controller stopped")


if __name__ == "__main__":
    node = PickPlaceNode()
    node.run()
