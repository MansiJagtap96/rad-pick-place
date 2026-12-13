
import json
import logging
import os
import threading
from pathlib import Path

import paho.mqtt.client as mqtt

from iodd_parser import IODDParser
from gripper import SimulatedGripper


# --------------------------------------------------
# Configuration
# --------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[1]
IODD_FILE = PROJECT_ROOT / "config" / "TwoGrip-TG200-IODD1.1.xml"

BROKER_HOST = os.getenv("MQTT_HOST", "127.0.0.1")
BROKER_PORT = 1883

TOPIC_COMMAND = "rad/gripper/command"
TOPIC_STATUS = "rad/gripper/status"
TOPIC_PROCESS_IN = "rad/gripper/process_data/in"
TOPIC_PROCESS_OUT = "rad/gripper/process_data/out"
TOPIC_PARAMETER_REQUEST = "rad/gripper/parameter/request"
TOPIC_PARAMETER_RESPONSE = "rad/gripper/parameter/response"
TOPIC_EVENT = "rad/gripper/event"


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)

logger = logging.getLogger("gripper_iodd_node")


# --------------------------------------------------
# Gripper IODD MQTT Node
# --------------------------------------------------

class GripperIODDNode:

    def __init__(self):

        # Load and validate IODD.
        self.parser = IODDParser(IODD_FILE)

        if not self.parser.validate():
            raise RuntimeError("IODD validation failed")

        self.iodd_data = self.parser.parse()
        self.variables = self.iodd_data["variables"]
        self.process_data = self.iodd_data["process_data"]

        # Locate parameters using their XML variable IDs.
        self.force_variable = self.variables.get("V_GrippingForce")
        self.counter_variable = self.variables.get("V_CycleCounter")

        if not self.force_variable or not self.counter_variable:
            raise ValueError("Required IODD parameters are missing")

        # Build parameter lookup using parsed indexes.
        self.parameters_by_index = {
            details["index"]: (variable_id, details)
            for variable_id, details in self.variables.items()
        }

        # Resolve process-data signals by their descriptive names.
        self.output_signals = self._resolve_signals(
            "ProcessDataOut"
        )
        self.input_signals = self._resolve_signals(
            "ProcessDataIn"
        )

        # Simulated physical gripper.
        initial_force = int(self.force_variable["default"])
        self.gripper = SimulatedGripper(
            settling_time=1.0,
            initial_force=initial_force,
        )

        # Protect against overlapping commands.
        self.command_lock = threading.Lock()
        self.worker_active = False

        # MQTT client.
        self.client = mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
            client_id="rad_gripper_iodd_node",
        )

        self.client.on_connect = self.on_connect
        self.client.on_message = self.on_message

        logger.info("IODD loaded and validated")
        logger.info("Gripping force index: %s", self.force_variable["index"])
        logger.info("Cycle counter index: %s", self.counter_variable["index"])
        logger.info("Process-data mappings resolved")

    # --------------------------------------------------
    # Dynamic process-data mapping
    # --------------------------------------------------

    def _resolve_signals(self, direction):

        signals = self.process_data.get(direction, {})
        resolved = {}

        for name, details in signals.items():

            label = name.lower()

            if direction == "ProcessDataOut":

                if "close" in label:
                    resolved["close"] = details

                elif "open" in label:
                    resolved["open"] = details

            elif direction == "ProcessDataIn":

                if "part" in label and "grip" in label:
                    resolved["part_gripped"] = details

                elif "gripper" in label and "open" in label:
                    resolved["gripper_open"] = details

                elif "gripper" in label and "closed" in label:
                    resolved["gripper_closed"] = details

        required = (
            {"close", "open"}
            if direction == "ProcessDataOut"
            else {"part_gripped", "gripper_open", "gripper_closed"}
        )

        missing = required - set(resolved)

        if missing:
            raise ValueError(
                f"Could not resolve {direction} signals: {missing}"
            )

        logger.info("%s mappings: %s", direction, resolved)

        return resolved

    @staticmethod
    def pack_process_data(signals, values):

        result = 0

        for signal_name, details in signals.items():

            if values.get(signal_name, False):
                bit = details["bit_offset"]
                result |= 1 << bit

        return result

    # --------------------------------------------------
    # MQTT connection
    # --------------------------------------------------

    def on_connect(self, client, userdata, flags, reason_code, properties):

        if reason_code != 0:
            logger.error("MQTT connection failed: %s", reason_code)
            return

        logger.info("Connected to MQTT broker")

        client.subscribe(TOPIC_COMMAND, qos=1)
        client.subscribe(TOPIC_PARAMETER_REQUEST, qos=1)

        self.publish_status()

    def publish_json(self, topic, payload):

        self.client.publish(
            topic,
            json.dumps(payload),
            qos=1,
        )

    # --------------------------------------------------
    # Status publishing
    # --------------------------------------------------

    def publish_status(self):

        status = self.gripper.get_status()

        # Translate simulator status into IODD signal names.
        input_values = {
            "part_gripped": status["PartGripped"],
            "gripper_open": status["GripperOpen"],
            "gripper_closed": status["GripperClosed"],
        }

        # Pack bits using offsets parsed from XML.
        process_data_value = self.pack_process_data(
            self.input_signals,
            input_values,
        )

        self.publish_json(
            TOPIC_STATUS,
            {
                "status": status,
                "gripping_force": self.gripper.gripping_force,
                "process_data_in": process_data_value,
            },
        )

        self.publish_json(
            TOPIC_PROCESS_IN,
            {
                "value": process_data_value,
                "signals": input_values,
            },
        )

    # --------------------------------------------------
    # Command handling
    # --------------------------------------------------

    def on_message(self, client, userdata, message):

        try:
            payload = json.loads(message.payload.decode())

            if message.topic == TOPIC_COMMAND:
                self.handle_command(payload)

            elif message.topic == TOPIC_PARAMETER_REQUEST:
                self.handle_parameter_request(payload)

        except PermissionError as error:

            # Access-control failures are expected protocol outcomes, not
            # reasons to let an exception escape the Paho callback thread.
            logger.warning("Parameter request rejected: %s", error)

            response = {
                "request_id": payload.get("request_id") if isinstance(payload, dict) else None,
                "operation": payload.get("operation") if isinstance(payload, dict) else None,
                "index": payload.get("index") if isinstance(payload, dict) else None,
                "success": False,
                "error": str(error),
            }

            try:
                rejected_index = int(payload.get("index"))
                variable_id, parameter = self.parameters_by_index[rejected_index]
                response["parameter"] = parameter["name"]
                response["access"] = parameter["access"]
            except (AttributeError, TypeError, ValueError, KeyError):
                pass

            self.publish_json(TOPIC_PARAMETER_RESPONSE, response)
            self.publish_json(
                TOPIC_EVENT,
                {
                    "event": "parameter_write_rejected",
                    "index": response.get("index"),
                    "error": str(error),
                },
            )

        except (ValueError, TypeError, KeyError) as error:

            logger.error("Invalid MQTT message: %s", error)

            self.publish_json(
                TOPIC_EVENT,
                {
                    "event": "invalid_message",
                    "error": str(error),
                },
            )

    def handle_command(self, payload):

        action = str(payload.get("command", "")).lower()

        if action not in {"open", "close"}:
            raise ValueError("Command must be 'open' or 'close'")

        # Reject commands while another action is executing.
        with self.command_lock:

            if self.worker_active:
                self.publish_json(
                    TOPIC_EVENT,
                    {
                        "event": "command_rejected",
                        "reason": "Gripper is busy",
                        "command": action,
                    },
                )
                return

            self.worker_active = True

        # Publish ProcessDataOut command bits.
        output_values = {
            "open": action == "open",
            "close": action == "close",
        }

        output_value = self.pack_process_data(
            self.output_signals,
            output_values,
        )

        self.publish_json(
            TOPIC_PROCESS_OUT,
            {
                "value": output_value,
                "signals": output_values,
            },
        )

        # Run the physical simulation outside the MQTT callback.
        worker = threading.Thread(
            target=self.execute_command,
            args=(action, payload),
            daemon=True,
        )

        worker.start()

    def execute_command(self, action, payload):

        try:

            if action == "open":

                self.gripper.open_gripper()

                self.publish_json(
                    TOPIC_EVENT,
                    {"event": "gripper_opened"},
                )

            elif action == "close":

                # The vision/controller node supplies this value.
                object_detected = payload.get("object_detected", True)

                if not isinstance(object_detected, bool):
                    raise ValueError("object_detected must be true or false")

                success = self.gripper.close_gripper(
                    object_detected=object_detected
                )

                if success:
                    self.publish_json(
                        TOPIC_EVENT,
                        {"event": "grasp_success"},
                    )
                else:
                    self.publish_json(
                        TOPIC_EVENT,
                        {
                            "event": "missed_grasp",
                            "message": "Gripper closed but no part was detected",
                        },
                    )

        except Exception as error:

            logger.exception("Gripper command failed")

            self.publish_json(
                TOPIC_EVENT,
                {
                    "event": "command_error",
                    "error": str(error),
                },
            )

        finally:

            # Clear output command bits after execution.
            self.publish_json(
                TOPIC_PROCESS_OUT,
                {
                    "value": 0,
                    "signals": {
                        "open": False,
                        "close": False,
                    },
                },
            )

            self.publish_status()

            with self.command_lock:
                self.worker_active = False

    # --------------------------------------------------
    # Acyclic parameter access
    # --------------------------------------------------

    def handle_parameter_request(self, payload):

        operation = str(payload.get("operation", "")).lower()
        index = payload.get("index")
        request_id = payload.get("request_id")

        try:
            index = int(index)
        except (TypeError, ValueError):
            raise ValueError("A valid parameter index is required")

        if index not in self.parameters_by_index:
            raise ValueError(f"Unknown parameter index: {index}")

        variable_id, parameter = self.parameters_by_index[index]
        access = parameter["access"]

        if operation == "read":

            if variable_id == "V_GrippingForce":
                value = self.gripper.gripping_force

            elif variable_id == "V_CycleCounter":
                value = self.gripper.get_status()["CycleCounter"]

            else:
                raise ValueError("Reading this parameter is not implemented")

        elif operation == "write":

            if access != "rw":
                raise PermissionError(
                    f"Parameter {index} is read-only"
                )

            if variable_id != "V_GrippingForce":
                raise ValueError("Writing this parameter is not implemented")

            value = payload.get("value")

            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError("Parameter value must be an integer")

            self.gripper.set_gripping_force(value)

        else:
            raise ValueError("Operation must be 'read' or 'write'")

        self.publish_json(
            TOPIC_PARAMETER_RESPONSE,
            {
                "request_id": request_id,
                "operation": operation,
                "index": index,
                "parameter": parameter["name"],
                "value": value,
                "access": access,
                "success": True,
            },
        )

        logger.info(
            "Parameter %s: %s = %s",
            operation,
            parameter["name"],
            value,
        )

    # --------------------------------------------------
    # Start and shutdown
    # --------------------------------------------------

    def run(self):

        logger.info("Connecting to MQTT broker...")

        self.client.connect(
            BROKER_HOST,
            BROKER_PORT,
            keepalive=60,
        )

        self.client.loop_start()

        logger.info("Gripper IODD node running")

        try:
            threading.Event().wait()

        except KeyboardInterrupt:
            logger.info("Shutdown requested")

        finally:
            self.client.loop_stop()
            self.client.disconnect()
            logger.info("Gripper IODD node stopped")


if __name__ == "__main__":

    node = GripperIODDNode()
    node.run()
