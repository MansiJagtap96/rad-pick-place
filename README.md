# Robotics Application Developer (RAD) – Pick and Place Prototype

A containerized robotics pick-and-place prototype combining ROS 2 vision publishing, TF2 coordinate transformation, MQTT communication, dynamic IODD parsing, and simulated gripper control with missed-grasp recovery.

**Implementation status:** ROS 2 vision and TF2 integration are implemented and tested in Docker Compose. The ROS 2 detection pipeline forwards transformed object poses through MQTT to the pick-and-place controller. Robot movement and gripper operation are simulated. UR5e simulation, MoveIt 2, and physical robot control are not implemented.

## 1. Project Overview

The application combines four main elements:

### ROS 2 Vision Pipeline
- Publishes simulated object poses using `geometry_msgs/PoseStamped`.
- Publishes confidence and validity information.
- Uses TF2 to transform poses from `camera_link` to `base_link`.
- Rejects invalid detections and detections below the confidence threshold of 0.70.
- Forwards transformed detections to MQTT through a ROS 2 MQTT bridge.

### IODD Parser and Gripper MQTT Bridge
- Loads and validates the TwoGrip TG200 IODD XML file.
- Dynamically resolves process-data mappings from the IODD.
- Simulates gripper open and close operations.
- Exposes gripper commands, status, events, and parameter access over MQTT.
- Supports gripping-force configuration and read-only cycle-counter access.

### Pick-and-Place Controller
- Receives transformed object detections through MQTT.
- Coordinates gripper operations through MQTT.
- Executes a simulated pick-and-place sequence.
- Verifies successful grasping before lifting.
- Detects missed grasps, reopens the gripper, and retries once.

## 2. System Architecture

The ROS 2 vision pipeline generates an object pose in the camera coordinate frame. TF2 transforms the pose into the robot base coordinate frame. A ROS 2 MQTT bridge forwards the transformed detection to the MQTT broker. The pick-and-place controller receives the detection and communicates with the gripper bridge.

```text
       ROS 2 Vision Node
               |
               | Pose + confidence + validity
               v
       TF2 Pose Transformer
     camera_link -> base_link
               |
               v
       ROS 2 MQTT Bridge
               |
               v
        MQTT Broker
         (Mosquitto)
               |
               v
    Pick-and-Place Controller
               |
               | Gripper commands
               v
        MQTT Broker
               |
               v
      Gripper MQTT Bridge
               |
               v
       Simulated Gripper
```

**Robot movement limitation:** The controller simulates robot movement using logged movement steps and delays. It does not currently control a simulated or physical UR5e robot.

## 3. Repository Structure

```text
rad-pick-place/
├── config/
│   └── TwoGrip-TG200-IODD1.1.xml
├── docker/
│   └── mosquitto/
│       └── mosquitto.conf
├── docs/
├── ros2_ws/
│   └── src/
│       └── rad_pick_place/
│           ├── launch/
│           │   └── vision_tf.launch.py
│           ├── rad_pick_place/
│           │   ├── vision_node.py
│           │   ├── transform_node.py
│           │   └── ros_mqtt_bridge.py
│           ├── package.xml
│           ├── setup.py
│           └── setup.cfg
├── src/
│   ├── iodd_parser.py
│   ├── gripper.py
│   ├── gripper_iodd_node.py
│   ├── vision_publisher_node.py
│   └── pick_place_node.py
├── tests/
│   └── test_gripper.py
├── Dockerfile
├── ros2.Dockerfile
├── compose.yaml
├── requirements.txt
├── README.md
└── .gitignore
```

## 4. Technologies Used

- Python 3
- ROS 2 Jazzy
- `rclpy`
- TF2 (`tf2_ros`, `tf2_geometry_msgs`)
- ROS 2 messages (`geometry_msgs`, `std_msgs`)
- MQTT
- Eclipse Mosquitto
- Paho MQTT Python client
- XML parsing with ElementTree
- pytest
- Docker
- Docker Compose
- Ubuntu / WSL2

## 5. IODD and Gripper Interface

The gripper bridge loads:

`config/TwoGrip-TG200-IODD1.1.xml`

The parser reads process-data definitions and parameter information from the IODD.

| Parameter / Process Data | Index / Bit | Access |
|---|---:|---|
| Gripping Force | Index 64 | Read / Write |
| Cycle Counter | Index 65 | Read Only |
| Part Gripped | Bit 0 | Input |
| Gripper Fully Open | Bit 1 | Input |
| Gripper Fully Closed | Bit 2 | Input |
| CmdClose | Bit 0 | Output |
| CmdOpen | Bit 1 | Output |

The gripper is software-simulated. The implementation demonstrates IODD-based mapping and command handling; it does not communicate with a physical IO-Link master or gripper.

## 6. ROS 2 Vision and TF2

The ROS 2 package is located in `ros2_ws/src/rad_pick_place`.

### Vision Node

The vision node publishes:
- `/vision/object_pose_camera`
- `/vision/object_confidence`
- `/vision/object_valid`

The pose is expressed in the `camera_link` frame.

### TF2 Transformation Node

The transformation node:
- Uses TF2 to transform poses from `camera_link` to `base_link`.
- Uses a static example transform between the two frames.
- Rejects invalid detections.
- Rejects detections below the confidence threshold of 0.70.
- Publishes accepted poses on `/vision/object_pose_base`.

### ROS 2 MQTT Bridge

The bridge:
- Subscribes to `/vision/object_pose_base`.
- Connects to the Mosquitto MQTT broker.
- Forwards a transformed object detection to `rad/vision/detections`.
- Allows the existing pick-and-place controller to receive ROS 2 detections.

**Current limitation:** The bridge forwards one detection and uses fixed confidence and validity values in its MQTT payload. A production implementation should preserve and synchronize the original detection metadata.

## 7. Pick-and-Place Workflow

The controller performs the following simulated sequence:

1. Receive an object detection.
2. Select the accepted object.
3. Move from Home to the Pre-Grasp position.
4. Move to the Grasp position.
5. Send the close command to the gripper.
6. Verify the grasp result.
7. Lift the object only after successful grasp verification.
8. Move to the Place position.
9. Open the gripper.
10. Retreat and return to Home.

### Missed-Grasp Recovery

If the gripper reports a missed grasp:
- The controller does not perform an empty lift.
- It opens the gripper.
- It retries the grasp once.
- It continues the pick-and-place sequence if the retry succeeds.

## 8. Running the Application

### Prerequisites
- Docker Engine
- Docker Compose
- Git

### Start all services

From the repository root:

```bash
docker compose up -d --build
```

### Check service status

```bash
docker compose ps
```

### View logs

```bash
docker compose logs -f ros2
```

```bash
docker compose logs -f controller
```

```bash
docker compose logs -f gripper
```

```bash
docker compose logs -f mosquitto
```

### Stop the application

```bash
docker compose down
```

## 9. Testing

Run the Python unit tests:

```bash
python -m pytest -v
```

Validate the Docker Compose configuration:

```bash
docker compose config --quiet
```

The implementation has been tested with:
- Five passing Python gripper tests.
- Docker Compose configuration validation.
- ROS 2 vision publishing.
- TF2 camera-to-base pose transformation.
- ROS 2 MQTT bridge connectivity and detection forwarding.
- MQTT communication between the controller and simulated gripper.
- Successful simulated pick-and-place workflow.
- Missed-grasp recovery, including prevention of an empty lift and one retry.

## 10. Current Implementation and Limitations

### Implemented
- Dynamic IODD XML parsing and validation.
- Gripper process-data and parameter mapping.
- Simulated gripper commands and status.
- MQTT communication using Paho and Mosquitto.
- ROS 2 vision publisher.
- TF2 camera-to-base pose transformation.
- Confidence and validity filtering.
- ROS 2 to MQTT detection bridge.
- Simulated pick-and-place controller.
- Grasp verification and missed-grasp recovery.
- Docker and Docker Compose integration.
- Python unit tests and container-based integration testing.

### Not Implemented
- Actual UR5e robot simulation.
- MoveIt 2 motion planning.
- Physical robot movement.
- Physical IO-Link master and gripper communication.
- Real camera integration.
- Real camera calibration and verified robot coordinate calibration.
- Collision checking and safety validation.
- Production-grade multi-object tracking and detection synchronization.

### Important Technical Limitations
- Robot movement is represented by controller logs and delays, not actual robot trajectories.
- The camera-to-base transform is an example static transform, not a verified UR5e calibration.
- The vision feed is simulated rather than produced by a real camera.
- The MQTT bridge currently forwards one detection and uses fixed metadata values.
- The gripper is simulated in software.

## 11. Future Improvements

- Integrate a UR5e simulation environment.
- Add MoveIt 2 for motion planning and collision checking.
- Connect real camera input and perform camera calibration.
- Synchronize pose, confidence, validity, timestamps, and detection IDs.
- Support multiple detections and continuous perception.
- Integrate a physical IO-Link master and gripper.
- Add broader end-to-end tests with a simulated robot.
- Improve error handling, logging, and recovery mechanisms.

## 12. Project Goal

This prototype demonstrates how ROS 2, TF2, MQTT, dynamic IODD parsing, and a simulated gripper can be integrated into a modular robotic pick-and-place workflow.

The implementation focuses on modular communication, coordinate transformation, device-description parsing, grasp verification, and failure recovery.
