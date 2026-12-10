
import time
import threading


class SimulatedGripper:

    def __init__(self, settling_time=1.0, initial_force=50):

        self.settling_time = settling_time
        self.gripping_force = initial_force

        self.is_open = True
        self.is_closed = False
        self.part_gripped = False

        self.cycle_counter = 0
        self.busy = False

        self.lock = threading.Lock()

    def get_status(self):

        with self.lock:
            return {
                "GripperOpen": self.is_open,
                "GripperClosed": self.is_closed,
                "PartGripped": self.part_gripped,
                "CycleCounter": self.cycle_counter,
                "Busy": self.busy,
            }

    def set_gripping_force(self, force):

        if not isinstance(force, int) or isinstance(force, bool):
            raise TypeError("Gripping force must be an integer")

        if not 0 <= force <= 100:
            raise ValueError("Gripping force must be between 0 and 100")

        with self.lock:
            self.gripping_force = force

    def open_gripper(self):

        with self.lock:

            if self.busy:
                raise RuntimeError("Gripper is already moving")

            self.busy = True

        try:
            time.sleep(self.settling_time)

            with self.lock:
                self.is_open = True
                self.is_closed = False
                self.part_gripped = False

        finally:
            with self.lock:
                self.busy = False

        print("Gripper opened")

    def close_gripper(self, object_detected=True):

        with self.lock:

            if self.busy:
                raise RuntimeError("Gripper is already moving")

            self.busy = True

        try:
            time.sleep(self.settling_time)

            with self.lock:
                self.is_open = False
                self.is_closed = True

                if object_detected:
                    self.part_gripped = True
                    self.cycle_counter += 1
                else:
                    self.part_gripped = False

        finally:
            with self.lock:
                self.busy = False

        if self.part_gripped:
            print("Object successfully gripped")
        else:
            print("WARNING: Missed grasp detected")

        return self.part_gripped


if __name__ == "__main__":

    gripper = SimulatedGripper(settling_time=1.0)

    print("Initial status:")
    print(gripper.get_status())

    print("\nClosing gripper with an object:")
    gripper.close_gripper(object_detected=True)
    print(gripper.get_status())

    print("\nOpening gripper:")
    gripper.open_gripper()
    print(gripper.get_status())

    print("\nClosing gripper without an object:")
    gripper.close_gripper(object_detected=False)
    print(gripper.get_status())
