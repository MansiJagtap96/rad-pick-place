import json
import os

import rclpy
from rclpy.node import Node
from geometry_msgs.msg import PoseStamped
import paho.mqtt.client as mqtt


class RosMqttBridge(Node):
    def __init__(self):
        super().__init__('ros_mqtt_bridge')

        self.broker_host = os.getenv('MQTT_HOST', '127.0.0.1')
        self.broker_port = 1883
        self.topic = 'rad/vision/detections'
        self.confidence = 0.95
        self.detection_count = 0
        self.forwarded = False

        self.client = mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
            client_id='rad_ros2_mqtt_bridge'
        )

        self.client.on_connect = self.on_connect
        self.client.on_disconnect = self.on_disconnect
        self.connected = False

        self.client.connect(self.broker_host, self.broker_port, 60)
        self.client.loop_start()

        self.pose_sub = self.create_subscription(
            PoseStamped,
            '/vision/object_pose_base',
            self.pose_callback,
            10
        )

        self.get_logger().info('ROS 2 to MQTT bridge started')

    def on_connect(self, client, userdata, flags, reason_code, properties):
        if not reason_code.is_failure:
            self.connected = True
            self.get_logger().info('Connected to MQTT broker')
        else:
            self.get_logger().error(
                f'MQTT connection failed: {reason_code}'
            )

    def on_disconnect(
        self, client, userdata, disconnect_flags, reason_code, properties
    ):
        self.connected = False
        self.get_logger().warning('Disconnected from MQTT broker')

    def pose_callback(self, msg):
        if self.forwarded:
            return

        if not self.connected:
            self.get_logger().warning('MQTT unavailable; pose not forwarded')
            return

        p = msg.pose.position
        self.detection_count += 1

        payload = {
            'detections': [
                {
                    'id': f'ros2_object_{self.detection_count}',
                    'valid': True,
                    'accepted': True,
                    'confidence': self.confidence,
                    'base_pose': {
                        'position': [p.x, p.y, p.z]
                    }
                }
            ]
        }

        info = self.client.publish(
            self.topic,
            json.dumps(payload),
            qos=1
        )

        if info.rc == mqtt.MQTT_ERR_SUCCESS:
            self.forwarded = True
            self.get_logger().info(
                f'Forwarded one object pose to MQTT: '
                f'x={p.x:.3f}, y={p.y:.3f}, z={p.z:.3f}'
            )
        else:
            self.get_logger().error('Failed to publish detection to MQTT')

    def destroy_node(self):
        self.client.loop_stop()
        self.client.disconnect()
        super().destroy_node()


def main(args=None):
    rclpy.init(args=args)
    node = RosMqttBridge()

    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
