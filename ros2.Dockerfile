FROM ros:jazzy-ros-base

RUN apt-get update && \
    apt-get install -y python3-pip && \
    python3 -m pip install --break-system-packages paho-mqtt==2.2.0 && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /workspace/ros2_ws

COPY ros2_ws/src /workspace/ros2_ws/src

RUN bash -lc "source /opt/ros/jazzy/setup.bash && colcon build --symlink-install"

CMD ["bash", "-lc", "source /opt/ros/jazzy/setup.bash && source /workspace/ros2_ws/install/setup.bash && ros2 launch rad_pick_place vision_tf.launch.py"]
