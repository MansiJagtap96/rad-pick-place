
import xml.etree.ElementTree as ET
from pathlib import Path
import json


# IODD XML namespaces
NS = {
    "iodd": "http://www.io-link.com/IODD/2010/10",
    "xsi": "http://www.w3.org/2001/XMLSchema-instance",
}


class IODDParser:

    def __init__(self, xml_file):
        self.xml_file = Path(xml_file)

        if not self.xml_file.exists():
            raise FileNotFoundError(
                f"IODD file not found: {self.xml_file}"
            )

        self.root = ET.parse(self.xml_file).getroot()

        # Convert XML text IDs into readable names.
        self.texts = {
            item.get("id"): item.get("value")
            for item in self.root.findall(".//iodd:Text", NS)
        }

    def get_text(self, element):
        name = element.find("iodd:Name", NS)

        if name is None:
            return element.get("id", "Unknown")

        text_id = name.get("textId")

        return self.texts.get(text_id, text_id)

    def parse_variables(self):
        variables = {}

        for variable in self.root.findall(".//iodd:Variable", NS):

            datatype = variable.find("iodd:Datatype", NS)

            variables[variable.get("id")] = {
                "name": self.get_text(variable),
                "index": int(variable.get("index")),
                "access": variable.get("accessRights"),
                "default": variable.get("defaultValue"),
                "data_type": (
                    datatype.get(f"{{{NS['xsi']}}}type")
                    if datatype is not None else None
                ),
                "bit_length": (
                    int(datatype.get("bitLength"))
                    if datatype is not None
                    and datatype.get("bitLength")
                    else None
                ),
            }

        return variables

    def parse_process_data(self):
        process_data = {}

        for direction in ["ProcessDataIn", "ProcessDataOut"]:

            section = self.root.find(
                f".//iodd:{direction}", NS
            )

            if section is None:
                continue

            signals = {}

            for item in section.findall(".//iodd:RecordItem", NS):

                name = self.get_text(item)

                signals[name] = {
                    "subindex": int(item.get("subindex")),
                    "bit_offset": int(item.get("bitOffset")),
                }

            process_data[direction] = signals

        return process_data

    def parse(self):
        return {
            "variables": self.parse_variables(),
            "process_data": self.parse_process_data(),
        }

    def validate(self):

        variables = self.parse_variables()
        process_data = self.parse_process_data()

        # Validate required parameters and access rights.
        required_variables = {
            "V_GrippingForce": "rw",
            "V_CycleCounter": "ro",
        }

        for variable_id, expected_access in required_variables.items():

            if variable_id not in variables:
                raise ValueError(
                    f"Missing variable: {variable_id}"
                )

            actual_access = variables[variable_id]["access"]

            if actual_access != expected_access:
                raise ValueError(
                    f"{variable_id}: expected access "
                    f"{expected_access}, got {actual_access}"
                )

        # Validate process-data sections and bit positions.
        for direction in ["ProcessDataIn", "ProcessDataOut"]:

            section = self.root.find(
                f".//iodd:{direction}", NS
            )

            if section is None:
                raise ValueError(
                    f"Missing process-data section: {direction}"
                )

            bit_length = int(section.get("bitLength"))

            signals = process_data[direction]
            used_bits = set()

            for name, signal in signals.items():

                bit = signal["bit_offset"]

                if not 0 <= bit < bit_length:
                    raise ValueError(
                        f"Invalid bit position for {name}: {bit}"
                    )

                if bit in used_bits:
                    raise ValueError(
                        f"Duplicate bit position: {bit}"
                    )

                used_bits.add(bit)

        return True


if __name__ == "__main__":

    # Find the project directory automatically.
    project_root = Path(__file__).resolve().parents[1]

    xml_path = (
        project_root
        / "config"
        / "TwoGrip-TG200-IODD1.1.xml"
    )

    # Create parser.
    parser = IODDParser(xml_path)

    # Validate the IODD configuration.
    if parser.validate():
        print("IODD validation successful!")

    # Extract and display configuration.
    result = parser.parse()

    print(json.dumps(result, indent=4))

