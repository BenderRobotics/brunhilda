from bs4 import BeautifulSoup


def test_subtest_using_enum_as_parameters_show_parameters_in_issue_list(generated_reports: dict[str, BeautifulSoup]):
    """
    GIVEN generated Issue List report where are FAILED subtests using ENUM as parameters.
    WHEN inspecting the Issue List report ('issues.html').
    THEN Test ID contains ENUM class name and value name e.g., `My test (parameter=MyEnum.SOME_VALUE)`.
    """
    soup = generated_reports['issues']

    issues_table = soup.find('table', id='issues-table')
    rows = issues_table.select('tbody tr')

    enum_names = ['POWER_IN', 'COMMUNICATION', 'SENSOR_A']

    for i, row in enumerate(rows):
        cells = row.find_all('td')
        test_id_cell = cells[2].get_text(strip=True)

        assert 'Connectors' in test_id_cell  # Enum name in Test ID
        assert enum_names[i] in test_id_cell  # Enum value name in Test ID


def test_subtest_issue_title_using_enum_as_parameters(generated_reports: dict[str, BeautifulSoup]):
    """
    GIVEN generated Tests Summary report where are FAILED subtests using ENUM as parameters.
    WHEN inspecting the Test Summary report ('tests.html').
    THEN issue link title contains ENUM class name and value name e.g., `failed - parameter=MyEnum.SOME_VALUE`.
    """
    soup = generated_reports['tests']

    table = soup.find('table', id='test-summary-table')
    rows = table.select('tbody tr')

    enum_names = ['POWER_IN', 'COMMUNICATION', 'SENSOR_A']

    for i, row in enumerate(rows):
        cells = row.find_all('td')
        if i == 0:
            issue_link_cell = cells[5]
        else:
            issue_link_cell = cells[0]

        issue_link_icon_title = issue_link_cell.select_one('a i').get('title')

        assert f'Connectors.{enum_names[i]}' in issue_link_icon_title


def test_feature_test_name_for_subtest_using_enum_as_parameters(generated_reports: dict[str, BeautifulSoup]):
    """
    GIVEN generated Features Summary report where are subtests using ENUM as parameters.
    WHEN inspecting the Features Summary report ('features.html').
    THEN test name contains ENUM class name and value name e.g., `parameter:MyEnum.SOME_VALUE`.
    """
    soup = generated_reports['features']

    table = soup.find('table', class_='summary')
    subtest_items = table.select('div.collapsible__content ul li')

    enum_names = ['POWER_IN', 'COMMUNICATION', 'SENSOR_A']

    assert len(subtest_items) == len(enum_names)

    for i, li in enumerate(subtest_items):
        links = li.find_all('a')
        test_name = links[1].get_text(strip=True)

        expected_enum_str = f'Connectors.{enum_names[i]}'
        expected_param_str = f'connector:{expected_enum_str}'

        assert 'Connectors' in test_name
        assert enum_names[i] in test_name
        assert expected_param_str in test_name
