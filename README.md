# Robotics Application Developer (RAD) – Pick and Place Prototype

A Python-based prototype of a robotic pick-and-place application. It demonstrates dynamic IODD parsing, MQTT-based gripper communication, simulated vision detections, and pick-and-place control with missed-grasp recovery.

> **Implementation status:** This repository contains a working Python/MQTT simulation prototype. It is not yet a complete ROS 2 application, Dockerized deployment, or UR5e robot simulation.

## 1. Project Overview

The prototype is divided into three main components:

1. **IODD parser and gripper MQTT bridge**
   - Loads the TwoGrip TG200 IODD XML file at startup.
   - Reads process-data mappings from the IODD instead of relying on hardcoded bit offsets.
   - Simulates gripper open and close operations.
   - Exposes gripper commands, status, and parameter access over MQTT.

2. **Vision publisher**
   - Publishes simulated object detections over MQTT.
   - Includes object positions, confidence values, and validity information.
   - Applies an example camera-to-base coordinate transformation.
   - Rejects low-confidence and out-of-workspace detections.

3. **Pick-and-place controller**
   - Selects a valid detection.
   - Coordinates gripper operations through MQTT.
   - Simulates the pick-and-place sequence.
   - Checks whether an object was successfully grasped.
   - Reopens and retries after a missed grasp.

## 2. Repository Structure

```text
rad-pick-place/
├── config/
│   └── TwoGrip-TG200-IODD1.1.xml
├── docs/
├── src/
│   ├── iodd_parser.py
│   ├── gripper.py
│   ├── gripper_iodd_node.py
│   ├── vision_publisher_node.py
│   └── pick_place_node.py
├── tests/
│   └── test_gripper.py
├── .gitignore
└── README.md
```

## 3. Technologies Used

- Python 3
- MQTT
- Eclipse Mosquitto
- Paho MQTT Python client
- XML parsing with ElementTree
- pytest
- Ubuntu / WSL2

## 4. IODD and Gripper Interface

The gripper bridge loads:

`config/TwoGrip-TG200-IODD1.1.xml`

The parser reads process-data definitions and parameter information from the IODD.

### Process Data

**ProcessDataOut – commands**

| Signal | Description |
|---|---|
| CmdClose | Close gripper |
| CmdOpen | Open gripper |

**ProcessDataIn – status**

| Signal | Description |
|---|---|
| PartGripped | Object detected as grasped |
| GripperOpen | Gripper is open |
| GripperClosed | Gripper is closed |

Bit positions and subindices are resolved from the IODD.

### Acyclic Parameters

| Index | Parameter | Access |
|---|---|---|
| 64 | GrippingForce | Read / Write |
| 65 | CycleCounter | Read Only |

The gripper bridge checks parameter access permissions and rejects attempts to write to read-only parameters.

## 5. MQTT Interface

The local Mosquitto broker is used for communication.

| Topic | Purpose |
|---|---|
| `rad/gripper/command` | Gripper commands |
| `rad/gripper/status` | Gripper status |
| `rad/gripper/process_data/in` | Gripper input process data |
| `rad/gripper/process_data/out` | Gripper output process data |
| `rad/gripper/parameter/request` | Parameter read/write requests |
| `rad/gripper/parameter/response` | Parameter responses |
| `rad/gripper/event` | Gripper events |
| `rad/vision/detections` | Simulated vision detections |

## 6. Setup

The following instructions describe the tested local Python/MQTT prototype.

### Prerequisites

- Ubuntu or WSL2 Ubuntu
- Python 3
- pip and venv
- Eclipse Mosquitto MQTT broker

Install the required system packages:

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip mosquitto mosquitto-clients
```

Start Mosquitto:

```bash
sudo service mosquitto start
```

Create and activate a virtual environment:

```bash
cd ~/rad-pick-place
python3 -m venv .venv
source .venv/bin/activate
```

Install Python dependencies:

```bash
pip install paho-mqtt pytest
```

## 7. Running the Prototype

Run each component in a separate terminal.

Make sure the Mosquitto broker is running first.

### Terminal 1 – Gripper MQTT Bridge

```bash
cd ~/rad-pick-place
source .venv/bin/activate
python src/gripper_iodd_node.py
```

### Terminal 2 – Vision Publisher

```bash
cd ~/rad-pick-place
source .venv/bin/activate
python src/vision_publisher_node.py
```

### Terminal 3 – Pick-and-Place Controller

```bash
cd ~/rad-pick-place
source .venv/bin/activate
python src/pick_place_node.py
```

The controller waits for a valid vision detection and then runs the simulated pick-and-place sequence.

Stop a running component with `Ctrl+C`.

## 8. Testing

Run the automated gripper tests:

```bash
cd ~/rad-pick-place
source .venv/bin/activate
python -m pytest -v
```

The gripper tests cover initial status, successful grasp, missed grasp, opening, and gripping-force configuration.

### Missed-Grasp Recovery Test

To simulate a missed grasp on the first attempt:

```bash
RAD_SIMULATE_MISSED_GRASP_ONCE=1 python src/pick_place_node.py
```

The expected behavior is:

1. The first grasp attempt is unsuccessful.
2. The controller detects the missed grasp.
3. It does not proceed with an empty lift.
4. It commands the gripper to reopen.
5. It retries the grasp.
6. After a successful retry, it continues to the place operation.

This test exercises the controller's recovery logic using the simulated gripper.

### Inspect Vision Messages

In another terminal:

```bash
mosquitto_sub -h localhost -t rad/vision/detections
```

This displays the simulated detection messages published by the vision component.

## 9. Current Implementation and Limitations

### Implemented and tested

- Dynamic IODD XML parsing.
- Gripper process-data mapping from IODD definitions.
- Simulated gripper open and close operations.
- MQTT communication between the prototype components.
- Read/write access handling for the configured gripper parameters.
- Simulated vision detections.
- Confidence and workspace filtering.
- Example camera-to-base coordinate transformation.
- Pick-and-place controller sequence.
- Grip verification and missed-grasp retry logic.
- Automated gripper unit tests.

### Not yet implemented

- ROS 2 node integration using `rclpy`.
- ROS 2 TF2 broadcasting and transformations.
- UR5e simulation and actual robot motion.
- MoveIt 2 or another robot motion-planning integration.
- Dockerfile and Docker Compose deployment.
- One-command container startup.
- Integration with physical gripper hardware and a real IO-Link master.
- Calibration of the example vision transformation against a real camera and robot.

**Important:** Robot movements in the current controller are simulated through program logs and timing delays. They do not command a physical or simulated UR5e robot.

The camera-to-base transformation and workspace boundaries are example simulation values, not verified robot calibration data.

## 10. Possible Future Improvements

- Convert the Python components into ROS 2 packages and nodes.
- Integrate ROS 2 TF2 for coordinate transformations.
- Connect the controller to a UR5e simulation.
- Add motion planning and collision checking.
- Containerize the application and MQTT broker.
- Add integration tests for MQTT communication and failure handling.
- Integrate a real vision system and IO-Link hardware.

## 11. Author

**Mansi Jagtap**

GitHub: https://github.com/MansiJagtap96

Repository: https://github.com/MansiJagtap96/rad-pick-place
