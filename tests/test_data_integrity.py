from src.validate_inputs import validate


def test_packaged_input_workbook_is_consistent():
    messages = validate()
    assert messages[-1] == "All input checks passed."
