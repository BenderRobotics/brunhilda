import pytest
from bs4 import BeautifulSoup


@pytest.mark.only_actual_data
def test_issues_list_contains_expected_failure_and_unexpected_success(generated_reports: dict[str, BeautifulSoup]):
    """
    GIVEN generated Issue List report for test suite containing @expectedFailure tests.
    WHEN inspecting the Issue List report ('issues.html').
    THEN both unexpected success (test_01 / TC01) and expected failure (test_02 / TC02) are present in the issues table.
    """
    soup = generated_reports['issues']
    issues_table = soup.find('table', id='issues-table')
    assert issues_table is not None

    rows = issues_table.select('tbody tr')
    table_text = ' '.join(row.get_text(separator=' ', strip=True) for row in rows)

    assert 'TC01' in table_text or 'test_01' in table_text
    assert 'UNEXPECTED-SUCCESS' in table_text or 'unexpected' in table_text.lower()

    assert 'TC02' in table_text or 'test_02' in table_text
    assert 'EXPECTED-FAILURE' in table_text or 'expected' in table_text.lower()


@pytest.mark.only_actual_data
def test_json_output_records_expected_failure_and_unexpected_success(generated_reports: dict[str, BeautifulSoup]):
    """
    GIVEN generated JSON outputs ('issues.json' and 'tests.json').
    WHEN inspecting the serialized structures.
    THEN issues.json contains unexpected_successes and expected_failures lists,
         and tests.json tracks individual test results.
    """
    issues_json = generated_reports.get('issues_json', {})
    tests_json = generated_reports.get('tests_json', {})

    unexpected_successes = issues_json.get('unexpected_successes', [])
    expected_failures = issues_json.get('expected_failures', [])

    assert len(unexpected_successes) == 1
    ux_issue = unexpected_successes[0]
    assert ux_issue['result'] == 'UNEXPECTED-SUCCESS'
    assert 'TC01' in ux_issue['test_uuid'] or 'test_01' in ux_issue['test']
    assert ux_issue['message'] == 'Test is expected to fail, but it unexpectedly succeeded.'

    assert len(expected_failures) == 1
    xf_issue = expected_failures[0]
    assert xf_issue['result'] == 'EXPECTED-FAILURE'
    assert 'TC02' in xf_issue['test_uuid'] or 'test_02' in xf_issue['test']

    all_tests = tests_json.get('tests', [])
    test_results = {t['test_id']: t['result'] for t in all_tests}

    assert test_results.get('TestSuite.test_01') == 'UNEXPECTED-SUCCESS'
    assert test_results.get('TestSuite.test_02') == 'EXPECTED-FAILURE'
