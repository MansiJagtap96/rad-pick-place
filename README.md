# Robotics Application Developer (RAD) – Pick and Place Prototype

A Python-based robotic pick-and-place simulation prototype demonstrating dynamic IODD parsing, MQTT-based gripper communication, simulated vision detections, and pick-and-place control with missed-grasp recovery.

**Implementation status:** The Python/MQTT prototype is Dockerized and has been tested using Docker Compose. It is not a complete ROS 2 application and does not include UR5e simulation or actual robot motion.

## 1. Project Overview

The application consists of three main components and an MQTT message broker.

### IODD Parser and Gripper MQTT Bridge
- Loads and validates the TwoGrip TG200 IODD XML file.
- Resolves process-data mappings dynamically from the IODD.
- Simulates gripper open and close operations.
- Exposes gripper commands, status, events, and parameter access over MQTT.
- Supports gripping-force configuration and read-only cycle-counter access.

### Vision Publisher
- Publishes simulated object detections over MQTT.
- Includes object positions, confidence values, and validity information.
- Applies an example camera-to-base coordinate transformation.
- Rejects low-confidence and out-of-workspace detections.

### Pick-and-Place Controller
- Selects valid object detections.
- Coordinates gripper operations through MQTT.
- Executes a simulated pick-and-place sequence.
- Verifies successful grasping before lifting.
- Detects missed grasps, reopens the gripper, and retries.

## 2. Architecture

The prototype uses MQTT for communication between independent Python processes.

```text
             Simulated Vision
                    |
                    | MQTT detections
                    v
             Pick-and-Place
               Controller
                    |
                    | MQTT commands
                    v
             Eclipse Mosquitto
                MQTT Broker
                    |
                    v
           Gripper MQTT Bridge
                    |
                    v
             Simulated Gripper

       All components run in Docker containers.
```

## 3. Repository Structure

```text
rad-pick-place/
├── config/
│   └── TwoGrip-TG200-IODD1.1.xml
├── docker/
│   └── mosquitto/
│       └── mosquitto.conf
├── docs/
├── src/
│   ├── iodd_parser.py
│   ├── gripper.py
│   ├── gripper_iodd_node.py
│   ├── vision_publisher_node.py
│   └── pick_place_node.py
├── tests/
│   └── test_gripper.py
├── Dockerfile
├── compose.yaml
├── requirements.txt
├── README.md
└── .gitignore
```

## 4. Technologies Used

- Python 3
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

### ProcessDataOut – Commands

| Signal | Description |
|---|---|
| CmdClose | Close gripper |
| CmdOpen | Open gripper |

### ProcessDataIn – Status

| Signal | Description |
|---|---|
| PartGripped | Object detected as grasped |
| GripperOpen | Gripper is open |
| GripperClosed | Gripper is closed |

Bit positions and subindices are resolved from the IODD rather than being manually duplicated in the application.

### Acyclic Parameters

| Index | Parameter | Access |
|---|---|---|
| 64 | GrippingForce | Read / Write |
| 65 | CycleCounter | Read Only |

The gripper bridge checks parameter access permissions and rejects attempts to write to read-only parameters.

## 6. MQTT Interface

The application uses Eclipse Mosquitto as its MQTT broker.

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

The MQTT broker hostname is configurable through the `MQTT_HOST` environment variable. Docker Compose uses the Mosquitto service name for container-to-container communication.

## 7. Run with Docker Compose

### Prerequisites

- Docker Engine or Docker Desktop
- Docker Compose
- For Windows users: WSL2 with Docker Desktop WSL integration enabled

### Build and start the application

Clone the repository:

```bash
git clone https://github.com/MansiJagtap96/rad-pick-place.git
cd rad-pick-place
```

Build the application image and start the containers:

```bash
docker compose up --build -d
```

Check container status:

```bash
docker compose ps
```

The application starts four services:

- Mosquitto MQTT broker
- Gripper MQTT bridge
- Vision publisher
- Pick-and-place controller

### View logs

View all service logs:

```bash
docker compose logs -f
```

View individual services:

```bash
docker compose logs -f controller
docker compose logs -f gripper
docker compose logs -f vision
```

### Stop the application

```bash
docker compose down
```

## 8. Running Locally Without Docker

### Prerequisites

- Ubuntu or WSL2 Ubuntu
- Python 3
- pip and venv
- Eclipse Mosquitto MQTT broker

Install system packages:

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
python3 -m venv .venv
source .venv/bin/activate
```

Install dependencies:

```bash
pip install -r requirements.txt
pip install pytest
```

Run each component in a separate terminal.

**Terminal 1 – Gripper MQTT Bridge**

```bash
python src/gripper_iodd_node.py
```

**Terminal 2 – Vision Publisher**

```bash
python src/vision_publisher_node.py
```

**Terminal 3 – Pick-and-Place Controller**

```bash
python src/pick_place_node.py
```

Stop a running component using `Ctrl+C`.

## 9. Testing

### Automated unit tests

Run:

```bash
python -m pytest -v
```

The current test suite contains five gripper tests:

- Initial gripper status
- Successful grasp
- Missed grasp
- Opening the gripper
- Gripping-force configuration

**Latest verified result:** 5 tests passed.

### Dockerized pick-and-place test

The normal pick-and-place workflow was tested using Docker Compose.

The controller:
1. Receives simulated vision detections.
2. Selects a valid object.
3. Executes the simulated approach and grasp sequence.
4. Verifies the gripper event.
5. Lifts and places the object.
6. Opens the gripper and returns to the home position.

### Missed-grasp recovery test

The controller supports a test mode that forces the first grasp attempt to fail.

Run:

```bash
RAD_SIMULATE_MISSED_GRASP_ONCE=1 docker compose up -d --force-recreate controller
```

Inspect the controller logs:

```bash
docker compose logs --tail=100 controller
```

Expected behavior:

1. The first grasp attempt fails.
2. The controller receives a `missed_grasp` event.
3. The controller prevents an empty lift.
4. It commands the gripper to reopen.
5. It retries the grasp.
6. The second attempt succeeds.
7. The controller completes the simulated place operation.

**Latest verified result:** The normal pick-and-place workflow and missed-grasp recovery workflow both completed successfully in Docker.

## 10. Current Implementation and Limitations

### Implemented

- Dynamic IODD XML parsing and validation.
- Gripper process-data mapping from IODD definitions.
- Simulated gripper open and close operations.
- MQTT communication between application components.
- Read/write access handling for configured gripper parameters.
- Simulated vision detections.
- Confidence and workspace filtering.
- Example camera-to-base coordinate transformation.
- Pick-and-place controller sequence.
- Grip verification and missed-grasp retry logic.
- Docker image and Docker Compose deployment.
- Five automated Python unit tests.

### Not yet implemented

- Native ROS 2 node integration using `rclpy`.
- ROS 2 TF2 broadcasting and transformations.
- UR5e simulation and actual robot motion.
- MoveIt 2 motion planning and execution.
- Integration with physical gripper hardware and a real IO-Link master.
- Real camera calibration and robot coordinate validation.
- Full ROS 2 integration and end-to-end robot simulation tests.

**Important:** Robot movements in the current controller are simulated through program logs and timing delays. They do not command a physical robot or a simulated UR5e.

The camera-to-base transformation and workspace boundaries are example simulation values, not verified robot calibration data.

Docker Compose currently runs the Python/MQTT prototype; it does not run ROS 2 or UR5e.

## 11. Future Improvements

- Convert the Python components into ROS 2 packages and nodes.
- Integrate ROS 2 TF2 for coordinate transformations.
- Connect the controller to a UR5e simulation.
- Add MoveIt 2 motion planning and collision checking.
- Add integration tests for MQTT communication and failure handling.
- Integrate a real vision system and IO-Link hardware.

## 12. Author

**Mansi Jagtap**

GitHub: https://github.com/MansiJagtap96

Repository: https://github.com/MansiJagtap96/rad-pick-place
