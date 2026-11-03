import re
import sys
from pathlib import Path

import pytest
from bs4 import BeautifulSoup, Tag

from brunhilda import BRunhilda, BRunhildaTestLoader
from brunhilda.parser import StepFormattingWarning


def _extract_steps_from_tbody(tbody: Tag) -> list[dict[str, str]]:
    """Helper for steps extraction from test__steps table in HTML report."""
    steps = []
    for tr in tbody.find_all('tr'):
        cells = tr.find_all(['td', 'th'])
        if not cells:
            continue

        step_number = cells[0].get_text(strip=True)
        description = cells[1].get_text(separator=' ', strip=True) if len(cells) > 1 else ''
        expectation = cells[2].get_text(separator=' ', strip=True) if len(cells) > 2 else ''

        steps.append(
            {
                'number': step_number,
                'description': description,
                'expectation': expectation,
            }
        )
    return steps


def test_warning_on_invalid_test_steps_indentation():
    """
    GIVEN testsuite containing test with invalid indention in test steps.
    WHEN running the testsuite.
    THEN StepFormattingWarning is issued containing details about the invalid indentation.
    """
    dummy_test_folder = Path(__file__).resolve().parent / 'data'

    # Reset loader state and temove cached 'test' module from previous run
    sys.modules.pop('test', None)
    suite = BRunhildaTestLoader().discover(dummy_test_folder, top_level_dir=dummy_test_folder)

    with pytest.warns(StepFormattingWarning) as warning_records:
        result = BRunhilda().run(suite)

    assert result is not None

    warning_messages = [str(w.message) for w in warning_records]
    pattern = re.compile(r'Badly formatted step in test "(?P<test_id>[^"]+)", step (?P<step>\d+)')
    for msg in warning_messages:
        match = pattern.search(msg)
        assert match is not None
        assert match.group('test_id')
        assert match.group('step').isdigit()

    assert any(
        ('invalid_indentation' in msg or 'test01' in msg) and 'step 13' in msg.lower() for msg in warning_messages
    )

    assert any(
        ('invalid_indentation2' in msg or 'test02' in msg) and 'step 1' in msg.lower() for msg in warning_messages
    )


def test_not_missing_chars_in_test_steps(generated_reports: dict[str, BeautifulSoup]):
    """
    GIVEN test plan report containing test with not-well formatted test steps.
    WHEN inspecting the test plan.
    THEN any first line char of test steps shouldn't be missing.
    """
    soup = generated_reports['plan']

    # --- test01 ---
    test1_section = soup.find(id='invalid_indentation_automatic')
    assert test1_section is not None

    test1_steps_tbody = test1_section.find(class_='test__steps').find('table').find('tbody')
    assert test1_steps_tbody is not None

    test1_steps = _extract_steps_from_tbody(test1_steps_tbody)
    assert len(test1_steps) == 13

    for step in test1_steps[:12]:
        assert 'Read value' in step['description']
        assert 'Value' in step['expectation']
        assert 'ead value' not in step['description'].replace('Read value', '')

    step13 = test1_steps[12]
    step13_desc = step13['description']

    assert 'Insert USB memory stick into the PC and compare current number of files' in step13_desc
    assert 'with the number of files before triggering export.' in step13_desc
    assert 'Then execute steps 18) - 19) for each log file.' in step13_desc
    assert 'Lorem ipsum.' in step13['expectation']

    assert 'ith the number of files' not in step13_desc.replace('with the number of files', '')
    assert 'hen execute steps' not in step13_desc.replace('Then execute steps', '')

    # --- test02 ---
    test2_section = soup.find(id='invalid_indentation2_automatic')
    assert test2_section is not None

    test2_steps_tbody = test2_section.find(class_='test__steps').find('table').find('tbody')
    assert test2_steps_tbody is not None

    test2_steps = _extract_steps_from_tbody(test2_steps_tbody)
    assert len(test2_steps) == 2

    for step in test2_steps:
        desc = step['description']
        assert 'Step 1' in desc
        assert 'Another row of step1.' in desc
        assert 'Exp 1' in step['expectation']

        assert 'nother row of step1.' not in desc.replace('Another row of step1.', '')
