from launch import LaunchDescription
from launch_ros.actions import Node


def generate_launch_description():
    return LaunchDescription([
        Node(
            package='tf2_ros',
            executable='static_transform_publisher',
            name='camera_to_base_transform',
            arguments=[
                '--x', '0.4',
                '--y', '0.0',
                '--z', '0.3',
                '--frame-id', 'base_link',
                '--child-frame-id', 'camera_link',
            ],
            output='screen'
        ),
        Node(
            package='rad_pick_place',
            executable='vision_node',
            output='screen'
        ),
        Node(
            package='rad_pick_place',
            executable='transform_node',
            output='screen'
        ),
        Node(
            package='rad_pick_place',
            executable='ros_mqtt_bridge',
            output='screen'
        ),
    ])
