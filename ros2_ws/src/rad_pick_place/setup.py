from setuptools import setup
from glob import glob
import os

package_name = 'rad_pick_place'

setup(
    name=package_name,
    version='0.1.0',
    packages=[package_name],
    data_files=[
        ('share/ament_index/resource_index/packages',
         ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        (os.path.join('share', package_name, 'launch'),
         glob('launch/*.launch.py')),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='RAD Developer',
    maintainer_email='maintainer@example.com',
    description='ROS 2 vision and TF2 pipeline',
    license='MIT',
    entry_points={
        'console_scripts': [
            'vision_node = rad_pick_place.vision_node:main',
            'transform_node = rad_pick_place.transform_node:main',
            'ros_mqtt_bridge = rad_pick_place.ros_mqtt_bridge:main',
        ],
    },
)
