from __future__ import annotations

from copy import deepcopy

from ..data import Flag
from .html_output import HtmlOutput

try:
    from ..__version__ import version as brunhilda_version
except ImportError:
    brunhilda_version = 'unknown'


class HtmlTestPlanOutput(HtmlOutput):
    """
    Generates an HTML report containing test plan description.
    """

    def print(
        self, name: str, testsuite: dict, levels: tuple[str, ...] | None, user_data: dict[str, str] | None = None
    ) -> str:
        """
        Prints test plan to HTML document.

        :param name: name of the output report
        :param testsuite: BRunhilda test suite,
        :param levels: level of tests which plan will be printed
        :param user_data: additional data passed by a user
        :return: HTML string
        """
        template = self.load_template('test-plan.html.jinja2')
        entries = []

        for tests in testsuite.values():
            for test in tests:
                if Flag.HIDDEN in test['flags']:
                    continue

                if (levels is None) or (test['level'] in levels):
                    if 'description' in test:
                        test['description'] = self._format_doc(test['description'])

                    if 'steps' in test:
                        for i, step in enumerate(test['steps']):
                            test['steps'][i]['description'] = self._format_doc(step['description'])
                            test['steps'][i]['expectation'] = self._format_doc(step['expectation'])

                    entries.append(deepcopy(test))

        rendered = template.render(
            name=name,
            preamble=self._include_preamble,
            tests=entries,
            user_data=user_data,
            brunhilda_version=brunhilda_version,
        )
        return rendered
