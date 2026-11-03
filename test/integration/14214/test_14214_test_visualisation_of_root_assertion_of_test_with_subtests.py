import json
from pathlib import Path

from bs4 import BeautifulSoup


def customize_issues(issues_file: Path) -> None:
    # Justify root error in T02
    with open(issues_file, 'r+', encoding='utf-8') as f:
        data = json.load(f)
        data['errors'][2]['justified'] = 'yes'
        f.seek(0)
        json.dump(data, f, indent=4)
        f.truncate()


def test_visualisation_of_root_assertion_in_test_with_subtests(generated_reports: dict[str, BeautifulSoup]):
    """
    GIVEN test summary and features summary reports containing two FAILED tests with ERRORED subtests,
          one of those root assertions is justified.
    WHEN inspecting the reports.
    THEN not justified root assertion test should contain warning icon and the justified one shouldn't.
    """
    test_summary_soup = generated_reports['tests']
    features_soup = generated_reports['features']

    # --- Test Summary validation ---
    table = test_summary_soup.find('table', id='test-summary-table')

    result_cells = table.select('tbody td.test__result')

    assert 'FAILED' == result_cells[0].find('a').get_text(strip=True)
    assert result_cells[0].find('i', class_='subtest-warning-icon') is not None

    assert 'PASSED' == result_cells[1].find('a').get_text(strip=True)

    # --- Features Summary ---
    features_table = features_soup.find('table', class_='summary')
    test_cells = features_table.select('tbody td[class*="feature-test--"]')

    first_btn = test_cells[0].find('button', class_='collapsible')
    assert 'feature-test--failed' in test_cells[0]['class']
    assert 'TestCase1.test_with_subtest_failed' in first_btn.get_text(strip=True)
    assert first_btn.find('i', class_='subtest-warning-icon') is not None

    second_btn = test_cells[1].find('button', class_='collapsible')
    assert 'feature-test--passed' in test_cells[1]['class']
    assert 'TestCase1.test_with_subtest_justified' in second_btn.get_text(strip=True)
    assert second_btn.find('i', class_='subtest-warning-icon') is None
