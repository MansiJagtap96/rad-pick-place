from src.gripper import SimulatedGripper


def test_initial_status():
    gripper = SimulatedGripper(settling_time=0)

    status = gripper.get_status()

    assert status["GripperOpen"] is True
    assert status["GripperClosed"] is False
    assert status["PartGripped"] is False
    assert status["CycleCounter"] == 0
    assert status["Busy"] is False


def test_successful_grasp():
    gripper = SimulatedGripper(settling_time=0)

    result = gripper.close_gripper(object_detected=True)
    status = gripper.get_status()

    assert result is True
    assert status["GripperClosed"] is True
    assert status["PartGripped"] is True
    assert status["CycleCounter"] == 1


def test_missed_grasp():
    gripper = SimulatedGripper(settling_time=0)

    result = gripper.close_gripper(object_detected=False)
    status = gripper.get_status()

    assert result is False
    assert status["GripperClosed"] is True
    assert status["PartGripped"] is False
    assert status["CycleCounter"] == 0


def test_opening_gripper():
    gripper = SimulatedGripper(settling_time=0)

    gripper.close_gripper(object_detected=True)
    gripper.open_gripper()

    status = gripper.get_status()

    assert status["GripperOpen"] is True
    assert status["GripperClosed"] is False
    assert status["PartGripped"] is False


def test_gripping_force():
    gripper = SimulatedGripper(settling_time=0)

    gripper.set_gripping_force(75)

    assert gripper.get_status()["CycleCounter"] == 0
    assert gripper.gripping_force == 75
