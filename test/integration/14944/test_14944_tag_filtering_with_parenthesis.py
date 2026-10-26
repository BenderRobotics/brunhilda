from pathlib import Path

from brunhilda import BRunhildaTestLoader


def test_tag_filtering_with_parenthesis():
    """
    GIVEN dummy module containing tests with defined tags.
    WHEN discovering test suite using `BRunhildaTestLoader` with defined tag filter.
    THEN found tests are corresponding with used tag filter.
    """
    dummy_test_folder = Path(__file__).resolve().parent / 'data'

    suite1 = BRunhildaTestLoader().discover(
        dummy_test_folder,
        top_level_dir=dummy_test_folder,
        tag_filter='execution == manual || environment == ENV_2 && priority == high',
    )
    assert suite1.countTestCases() == 3  # test_02, test_05, test_03

    suite2 = BRunhildaTestLoader().discover(
        dummy_test_folder,
        top_level_dir=dummy_test_folder,
        tag_filter='(execution == manual || environment == ENV_2) && priority == high',
    )
    assert suite2.countTestCases() == 1  # test_03

    suite3 = BRunhildaTestLoader().discover(
        dummy_test_folder,
        top_level_dir=dummy_test_folder,
        tag_filter='(priority == low || priority == mid) && (environment == ENV_1 || @flaky)',
    )
    assert suite3.countTestCases() == 2  # test_02, test_05

    suite4 = BRunhildaTestLoader().discover(
        dummy_test_folder,
        top_level_dir=dummy_test_folder,
        tag_filter='((@smoke || @flaky) && execution == automatic) || priority == low',
    )
    assert suite4.countTestCases() == 4  # test_01, test_02, test_03, test_05

    suite5 = BRunhildaTestLoader().discover(dummy_test_folder, tag_filter='!(@smoke || execution == manual)')
    assert suite5.countTestCases() == 1  # test_04

    suite6 = BRunhildaTestLoader().discover(
        dummy_test_folder,
        top_level_dir=dummy_test_folder,
        tag_filter='execution == automatic && (exec-time < 3s || exec-time >= 15s)',
    )
    assert suite6.countTestCases() == 2  # test_01, test_04

    suite7 = BRunhildaTestLoader().discover(
        dummy_test_folder, top_level_dir=dummy_test_folder, tag_filter='((@smoke && environment == ENV_1))'
    )
    assert suite7.countTestCases() == 1  # test_01
