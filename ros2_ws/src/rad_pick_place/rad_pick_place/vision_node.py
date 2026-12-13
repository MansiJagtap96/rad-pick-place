import rclpy
from rclpy.node import Node
from geometry_msgs.msg import PoseStamped
from std_msgs.msg import Float32, Bool


class VisionPublisher(Node):
    def __init__(self):
        super().__init__('vision_publisher')

        self.pose_pub = self.create_publisher(
            PoseStamped, '/vision/object_pose_camera', 10
        )
        self.confidence_pub = self.create_publisher(
            Float32, '/vision/object_confidence', 10
        )
        self.valid_pub = self.create_publisher(
            Bool, '/vision/object_valid', 10
        )

        self.timer = self.create_timer(2.0, self.publish_detection)
        self.get_logger().info('Vision publisher started')

    def publish_detection(self):
        pose = PoseStamped()
        pose.header.stamp = self.get_clock().now().to_msg()
        pose.header.frame_id = 'camera_link'

        pose.pose.position.x = 0.10
        pose.pose.position.y = 0.05
        pose.pose.position.z = 0.20

        pose.pose.orientation.w = 1.0

        confidence = Float32()
        confidence.data = 0.95

        valid = Bool()
        valid.data = confidence.data >= 0.70

        # Publish detection metadata before the pose.
        self.confidence_pub.publish(confidence)
        self.valid_pub.publish(valid)
        self.pose_pub.publish(pose)

        self.get_logger().info(
            f'Published object pose; confidence={confidence.data:.2f}, '
            f'valid={valid.data}'
        )


def main(args=None):
    rclpy.init(args=args)
    node = VisionPublisher()

    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
