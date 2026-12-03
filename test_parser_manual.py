import os
import tempfile
from runner_core.junit_parser import parse_junit_xml

SAMPLE_XML = """<?xml version="1.0" encoding="utf-8"?>
<testsuites>
  <testsuite name="pytest" tests="2" failures="1" time="1.25">
    <testcase classname="test_fast" file="test_fast.py" name="test_addition" time="0.002" />
    <testcase classname="test_fail" file="test_fail.py" name="test_intentional_failure" time="0.015">
      <failure message="AssertionError: Expected 42, got 99">assert 99 == 42</failure>
    </testcase>
  </testsuite>
</testsuites>
"""
if __name__ == "__main__":
    with tempfile.NamedTemporaryFile("w", suffix=".xml", delete=False, encoding="utf-8") as tempFile:
        tempFile.write(SAMPLE_XML)
        tmp_path = tempFile.name

    try:
        results = parse_junit_xml(tmp_path)
        for item in results:
            print(item)
        assert len(results) == 2
        assert results[0].node_id == "test_fast.py::test_addition"
        assert results[1].status == "FAILED"
        print("Parser XML valid!")
    finally:
        os.remove(tmp_path)