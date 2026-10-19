from __future__ import annotations

from .html_output import HtmlOutput

try:
    from ..__version__ import version as brunhilda_version
except ImportError:
    brunhilda_version = 'unknown'


class HtmlIssueListOutput(HtmlOutput):
    """
    Generates an HTML issue list page listing all tests issues.
    """

    def print(
        self,
        name: str,
        issues: dict,
        test_plan_paths: dict[str, str] | None = None,
        user_data: dict[str, str] | None = None,
    ) -> str:
        """
        Prints issue list

        :param name: name of the generated report file
        :param issues: BRunhilda issues
        :param user_data: additional data passed by a user
        :return: HTML string
        """
        template = self.load_template('issue-list.html.jinja2')
        rendered = template.render(
            name=name,
            preamble=self._include_preamble,
            reports=issues,
            user_data=user_data,
            test_plan_paths=test_plan_paths,
            document_path=self.path,
            brunhilda_version=brunhilda_version,
        )
        return rendered
