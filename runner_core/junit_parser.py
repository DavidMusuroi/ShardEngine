import xml.etree.ElementTree as ET
from runner_core.contracts import TestCaseOutcome

STATUS_TAGS = (("failure", "FAILED"), ("error", "ERROR"), ("skipped", "SKIPPED"))

def parse_junit_xml (xml_path: str) ->list[TestCaseOutcome]:
    """
    """

    try:
        root = ET.parse(xml_path).getroot()
    except (OSError, ET.ParseError):
        return []

    outcomes = [] # type: list[TestCaseOutcome]

    for testCase in root.iter("testcase"):
        classname =  testCase.attrib.get("classname", "")
        file_path = testCase.attrib.get("file") or (f"{classname.replace('.', '/')}.py" if classname else "unknown.py")
        node_id = f"{file_path}::{testCase.attrib.get('name', 'unknown')}"

        status, error_msg = "PASSED", None 
        for tag, mapped_status in STATUS_TAGS:
            element = testCase.find(tag)
            if element is not None:
                status = mapped_status
                error_msg = element.attrib.get("message") or (element.text or "").strip() or None 
                break
        outcomes.append(TestCaseOutcome(node_id=node_id, status=status, duration_seconds=float(testCase.attrib.get("time", 0.0)), error_message=error_msg,))

    return outcomes