import rclpy
from rclpy.node import Node
from rclpy.duration import Duration

from geometry_msgs.msg import PoseStamped
from std_msgs.msg import Float32, Bool
from tf2_ros import Buffer, TransformListener, TransformException
import tf2_geometry_msgs


class PoseTransformer(Node):
    def __init__(self):
        super().__init__('pose_transformer')

        self.confidence_threshold = 0.70

        # Store the latest vision information.
        self.latest_confidence = None
        self.latest_valid = None
        self.pending_pose = None

        self.tf_buffer = Buffer()
        self.tf_listener = TransformListener(self.tf_buffer, self)

        # Subscribe to all three vision topics.
        self.pose_sub = self.create_subscription(
            PoseStamped,
            '/vision/object_pose_camera',
            self.pose_callback,
            10
        )

        self.confidence_sub = self.create_subscription(
            Float32,
            '/vision/object_confidence',
            self.confidence_callback,
            10
        )

        self.valid_sub = self.create_subscription(
            Bool,
            '/vision/object_valid',
            self.valid_callback,
            10
        )

        # Publish only accepted, transformed poses.
        self.pose_pub = self.create_publisher(
            PoseStamped,
            '/vision/object_pose_base',
            10
        )

        self.get_logger().info(
            'Pose transformer started; confidence threshold=0.70'
        )

    def pose_callback(self, msg):
        self.pending_pose = msg
        self.process_pending_detection()

    def confidence_callback(self, msg):
        self.latest_confidence = msg.data
        self.process_pending_detection()

    def valid_callback(self, msg):
        self.latest_valid = msg.data
        self.process_pending_detection()

    def process_pending_detection(self):

        # Wait until all required information is available.
        if self.pending_pose is None:
            return

        if self.latest_confidence is None or self.latest_valid is None:
            return

        pose = self.pending_pose
        self.pending_pose = None

        # Reject detections marked invalid.
        if not self.latest_valid:
            self.get_logger().warning(
                'Detection rejected: vision marked it invalid'
            )
            return

        # Reject detections below the confidence threshold.
        if self.latest_confidence < self.confidence_threshold:
            self.get_logger().warning(
                f'Detection rejected: confidence '
                f'{self.latest_confidence:.2f} is below '
                f'{self.confidence_threshold:.2f}'
            )
            return

        # Transform the accepted pose into the robot base frame.
        try:
            transformed = self.tf_buffer.transform(
                pose,
                'base_link',
                timeout=Duration(seconds=1.0)
            )

            self.pose_pub.publish(transformed)

            p = transformed.pose.position

            self.get_logger().info(
                f'Accepted detection: confidence='
                f'{self.latest_confidence:.2f}; '
                f'Object in base_link: '
                f'x={p.x:.3f}, y={p.y:.3f}, z={p.z:.3f}'
            )

        except TransformException as error:
            self.get_logger().warning(
                f'Could not transform pose: {error}'
            )


def main(args=None):
    rclpy.init(args=args)
    node = PoseTransformer()

    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
