import json
import logging
import math
import os
import time
from datetime import datetime, timezone

import paho.mqtt.client as mqtt


# MQTT configuration
MQTT_HOST = os.getenv("MQTT_HOST", "localhost")
MQTT_PORT = 1883
MQTT_TOPIC = "rad/vision/detections"

# Camera-to-robot-base transform.
# These are example calibration values for simulation.
CAMERA_TO_BASE = {
    "x": 0.4,
    "y": 0.0,
    "z": 0.3,
    "yaw": 0.0,
}

# Simulated robot workspace
WORKSPACE = {
    "x_min": 0.2,
    "x_max": 0.9,
    "y_min": -0.6,
    "y_max": 0.6,
    "z_min": 0.05,
    "z_max": 0.8,
}

CONFIDENCE_THRESHOLD = 0.70
PUBLISH_INTERVAL = 3


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)

logger = logging.getLogger("vision_publisher")


def transform_position(camera_position):
    """Transform a position from camera frame to robot base frame."""

    x, y, z = camera_position

    yaw = CAMERA_TO_BASE["yaw"]

    # Rotate around the Z axis
    rotated_x = x * math.cos(yaw) - y * math.sin(yaw)
    rotated_y = x * math.sin(yaw) + y * math.cos(yaw)

    # Apply translation
    base_x = rotated_x + CAMERA_TO_BASE["x"]
    base_y = rotated_y + CAMERA_TO_BASE["y"]
    base_z = z + CAMERA_TO_BASE["z"]

    return [round(base_x, 4), round(base_y, 4), round(base_z, 4)]


def quaternion_from_yaw(yaw):
    """Create a quaternion for a rotation around the Z axis."""

    return [
        0.0,
        0.0,
        round(math.sin(yaw / 2), 6),
        round(math.cos(yaw / 2), 6),
    ]


def is_within_workspace(position):
    """Check whether a position is inside the simulated robot workspace."""

    x, y, z = position

    return (
        WORKSPACE["x_min"] <= x <= WORKSPACE["x_max"]
        and WORKSPACE["y_min"] <= y <= WORKSPACE["y_max"]
        and WORKSPACE["z_min"] <= z <= WORKSPACE["z_max"]
    )


def get_simulated_detections():
    """Generate sample detections in the camera coordinate frame."""

    return [
        {
            "id": "object_1",
            "position": [0.10, 0.10, 0.10],
            "yaw": 0.0,
            "confidence": 0.95,
        },
        {
            "id": "object_2",
            "position": [0.20, -0.10, 0.15],
            "yaw": 0.0,
            "confidence": 0.45,
        },
        {
            "id": "object_3",
            "position": [1.20, 0.00, 0.10],
            "yaw": 0.0,
            "confidence": 0.92,
        },
    ]


def process_detections():
    """Transform, validate and filter all simulated detections."""

    results = []

    for detection in get_simulated_detections():

        camera_position = detection["position"]

        base_position = transform_position(camera_position)

        confidence = detection["confidence"]

        rejection_reason = None

        if confidence < CONFIDENCE_THRESHOLD:
            rejection_reason = "low_confidence"

        elif not is_within_workspace(base_position):
            rejection_reason = "outside_workspace"

        accepted = rejection_reason is None

        base_yaw = detection["yaw"] + CAMERA_TO_BASE["yaw"]

        result = {
            "id": detection["id"],
            "camera_frame": "camera_link",
            "camera_pose": {
                "position": camera_position,
                "orientation": quaternion_from_yaw(
                    detection["yaw"]
                ),
            },
            "base_frame": "base_link",
            "base_pose": {
                "position": base_position,
                "orientation": quaternion_from_yaw(base_yaw),
            },
            "confidence": confidence,
            "valid": accepted,
            "accepted": accepted,
            "rejection_reason": rejection_reason,
        }

        results.append(result)

        if accepted:
            logger.info(
                "%s accepted at base position %s",
                detection["id"],
                base_position,
            )
        else:
            logger.warning(
                "%s rejected: %s",
                detection["id"],
                rejection_reason,
            )

    return results


class VisionPublisherNode:

    def __init__(self):
        self.client = mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
            client_id="rad_vision_publisher",
        )

        self.client.on_connect = self.on_connect
        self.client.on_disconnect = self.on_disconnect

    def on_connect(self, client, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            logger.error("MQTT connection failed: %s", reason_code)
        else:
            logger.info("Vision publisher connected to MQTT broker")

    def on_disconnect(
        self, client, userdata, disconnect_flags, reason_code, properties
    ):
        logger.warning("Disconnected from MQTT broker: %s", reason_code)

    def run(self):
        try:
            logger.info("Connecting to MQTT broker...")

            self.client.connect(MQTT_HOST, MQTT_PORT, 60)
            self.client.loop_start()

            while True:
                detections = process_detections()

                message = {
                    "timestamp": datetime.now(
                        timezone.utc
                    ).isoformat(),
                    "frame_id": "camera_link",
                    "detections": detections,
                }

                payload = json.dumps(message)

                info = self.client.publish(
                    MQTT_TOPIC,
                    payload,
                    qos=1,
                )

                info.wait_for_publish()

                if info.rc == mqtt.MQTT_ERR_SUCCESS:
                    logger.info(
                        "Published %d detections to %s",
                        len(detections),
                        MQTT_TOPIC,
                    )
                else:
                    logger.error("Failed to publish detections")

                time.sleep(PUBLISH_INTERVAL)

        except KeyboardInterrupt:
            logger.info("Stopping vision publisher...")

        except Exception:
            logger.exception("Vision publisher encountered an error")

        finally:
            self.client.loop_stop()
            self.client.disconnect()
            logger.info("Vision publisher stopped")


if __name__ == "__main__":
    node = VisionPublisherNode()
    node.run()
