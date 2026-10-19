from __future__ import annotations

import copy

from ..data import Summary
from .html_output import HtmlOutput

try:
    from ..__version__ import version as brunhilda_version
except ImportError:
    brunhilda_version = 'unknown'


class HtmlResultOutput(HtmlOutput):
    """
    Generates a detailed HTML report of the executed test run.
    """

    def print(self, env_info: dict, user_data: dict, result, summary: Summary, justified_record: bool = False) -> str:
        """
        Prints test result to HTML document.

        :param env_info: environment info dictionary
        :param user_data: user data dictionary
        :param result: test result from the test run
        :param summary: BRunhilda test result summary
        :return: HTML string
        """
        result = copy.deepcopy(result)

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

        for case in sorted(result['testcases'].values(), key=lambda item: item['id']):
            if 'description' in case:
                case['description'] = self._format_doc(case['description'])

            for test in case['tests']:
                if 'description' in test:
                    test['description'] = self._format_doc(test['description'])
                if 'output' in test:
                    test['output'] = self._format_terminal(test['output'])
                    test['output'] = self._format_logging(test['output'])
                if 'errors' in test:
                    test['errors'] = [self._format_terminal(err) for err in test['errors']]
                if 'steps' in test:
                    for i, step in enumerate(test['steps']):
                        test['steps'][i]['description'] = self._format_doc(step['description'])
                        test['steps'][i]['expectation'] = self._format_doc(step['expectation'])
                if test['subtests']:
                    stats = {'FAILED': 0, 'ERRORED': 0, 'SKIPPED': 0}
                    for subtest in test['subtests']:
                        subtests_results[subtest['result']] += 1

                        if subtest['result'] in stats:
                            stats[subtest['result']] += 1

                    stats = {k: v for k, v in stats.items() if v > 0}
                    test['subtests_stats'] = stats
                else:
                    subtests_results[test['result']] += 1

        show_suite_graph = all(
            test.get('result') == 'NOT-EXECUTED'
            for test_case in result['testcases'].values()
            for test in test_case.get('tests', [])
        )
        template = self.load_template('template.html.jinja2')
        rendered = template.render(
            preamble=self._include_preamble,
            env_info=env_info,
            user_data=user_data,
            result=result,
            summary=summary,
            document_path=self.path,
            brunhilda_version=brunhilda_version,
            justified_record=justified_record,
            subtests_results=subtests_results,
            suite_graph=show_suite_graph,
        )
        return rendered
