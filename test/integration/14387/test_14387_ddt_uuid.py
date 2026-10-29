import pytest
from bs4 import BeautifulSoup


def test_tests_have_id_tag(generated_reports: dict[str, BeautifulSoup]):
    """
    GIVEN HTML report containing tests with defined `@test-id` tag.
    WHEN inspecting the test summary report ('tests.html').
    THEN all tests except test_03 must have filled 'Test ID' column.
    """
    soup = generated_reports['tests']

    summary_table = soup.select_one('#test-summary-table').find('tbody')
    test_rows = summary_table.find_all('tr')
    assert len(test_rows) == 20  # 12 + 6 DDT cases + 2 plain tests

    for test in test_rows[:19]:  # the last row is test_03 with an empty @test-id
        test_id = test.find(class_='test__id').text
        assert test_id


@pytest.mark.only_actual_data
def test_generated_id_for_ddt_tests(generated_reports: dict[str, BeautifulSoup]):
    """
    GIVEN HTML report containing tests with defined `@test-id` tag including ddt tests using placeholder in `@test-id`.
    WHEN inspecting the test summary report ('tests.html').
    THEN ddt tests `@test-id` tag must have replaced placeholder with index number.
    """
    soup = generated_reports['tests']

    summary_table = soup.select_one('#test-summary-table').find('tbody')
    test_rows = summary_table.find_all('tr')
    assert len(test_rows) == 20  # 12 + 6 DDT cases + 2 plain test, see test/integration/14387/data/head/test.py

    for i, test in enumerate(test_rows):
        test_id = test.find(class_='test__id').text
        if i < 12:
            assert test_id == f'first_ddt-{i + 1}'
        elif i < 18:
            assert test_id == f'second_ddt-{i - 11}'
        elif i == 18:
            assert test_id == 'normal_test'
        else:
            assert test_id == ''


@pytest.mark.only_actual_data
def test_empty_test_id_tag(generated_reports: dict[str, BeautifulSoup]):
    """
    GIVEN HTML report containing among other things test with defined but empty `@test-id` tag.
    WHEN inspecting the test summary report ('tests.html').
    THEN test plan link placed on test name should contain fallback anchor (UUID) - {test name}_{level}.
    """
    soup = generated_reports['tests']

    summary_table = soup.select_one('#test-summary-table').find('tbody')
    test_rows = summary_table.find_all('tr')

    href = test_rows[19].find(class_='test__name').find('a')['href']
    assert href.endswith('#TestCaseB.test_03_automatic')
    # The link must also land on a real section in the test plan
    assert generated_reports['plan'].find('section', id='TestCaseB.test_03_automatic') is not None
