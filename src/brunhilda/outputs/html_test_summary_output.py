from __future__ import annotations

from copy import deepcopy

from ..data import Flag, Summary
from .html_output import HtmlOutput

try:
    from ..__version__ import version as brunhilda_version
except ImportError:
    brunhilda_version = 'unknown'


class HtmlTestSummaryOutput(HtmlOutput):
    """
    Generates an HTML report summarizing all executed tests from a test run.
    """

    def print(  # noqa: PLR0913
        self,
        *,
        name: str,
        testsuite: dict,
        summary: Summary,
        issue_list_path: str | None = None,
        test_plan_paths: dict[str, str] | None = None,
        user_data: dict[str, str] | None = None,
    ) -> str:
        """
        Prints test summary to HTML document.

        :param name: name of the produced file
        :param testsuite: BRunhilda tests
        :param summary: generated test summary
        :param issue_list_path: path to the issue list
        :param test_plan_paths: dict of paths to the level test plans
        :param user_data: additional data passed by a user
        :return: HTML string
        """
        entries = []
        subtests_results = {
            'PASSED': 0,
            'FAILED': 0,
            'ERRORED': 0,
            'JUSTIFIED': 0,
            'SKIPPED': 0,
            'EXPECTED-FAILURE': 0,
            'UNEXPECTED-SUCCESS': 0,
            'NOT-EXECUTED': 0,
        }

        for tests in testsuite.values():
            for test in tests:
                if Flag.HIDDEN in test['flags']:
                    continue

                entries.append(deepcopy(test))
                if test['subtests']:
                    for subtest in test['subtests']:
                        subtests_results[subtest['result']] += 1
                else:
                    subtests_results[test['result']] += 1

        template = self.load_template('summary-test.html.jinja2')
        rendered = template.render(
            name=name,
            preamble=self._include_preamble,
            tests=entries,
            summary=summary,
            issue_list_path=issue_list_path,
            test_plan_paths=test_plan_paths,
            user_data=user_data,
            brunhilda_version=brunhilda_version,
            suite_graph=any(test['result'] == 'NOT-EXECUTED' for test in entries),
            subtests_results=subtests_results,
        )
        return rendered
