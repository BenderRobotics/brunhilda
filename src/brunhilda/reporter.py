from __future__ import annotations

import configparser
import os
import re
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from typing import Callable, Sequence, overload

import simplejson as json
import yaml
from natsort import natsorted

from brunhilda.outputs.html_result_output import HtmlResultOutput

from .data import Flag, Summary
from .outputs.html_feature_summary_output import HtmlFeatureSummaryOutput
from .outputs.html_index_output import HtmlIndexOutput
from .outputs.html_issue_list_output import HtmlIssueListOutput
from .outputs.html_req_summary_output import HtmlReqSummaryOutput
from .outputs.html_test_plan_output import HtmlTestPlanOutput
from .outputs.html_test_summary_output import HtmlTestSummaryOutput
from .policies import CoveragePolicy, evaluate_result
from .rel_path import rel_path

try:
    from .__version__ import version as brunhilda_version
except ImportError:
    brunhilda_version = 'unknown'


class Reporter:
    def __init__(self, user_data: dict[str, str] = {}, user_stories: list[doorstop.Item] = []) -> None:  # noqa: F821  # ty: ignore[unresolved-reference]
        self._outputs: list[
            tuple[str, str, bool, bool]
        ] = []  # Tuple contains name, path, is generated, is justified record
        self._user_stories = user_stories
        self._requirements: dict[str, str | None] = {}  # key: req_id, value: out of scope reason (None == in scope)
        self._tests: dict = {}
        self._issues: dict = {}
        self._features: dict | None = None
        self._issue_list_path: str | None = None
        self._feature_list_path: str | None = None
        self._test_summary_path: str | None = None
        self._test_plan_paths = {'_': ''}
        self._user_data = user_data
        self._justification_executed = False
        self._bug_trackers: list[dict] = []
        self._tests_with_multiple_execution: set[str] = set()

    def _load(self, path: str | Path) -> dict:
        """
        Load JSON or yaml file.

        :param path: path to the file being loaded
        :return: dictionary of values loaded from the file
        """
        path = str(path)
        print(f'... loading {path}')

        with open(path, encoding='utf-8') as f:
            if path.endswith(('yaml', 'yml')):
                content = yaml.safe_load(f)
            elif path.endswith('json'):
                date_pattern = re.compile(r'^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}(?:\.\d+)?$')

                def datetime_parser(dct):
                    for k, v in dct.items():
                        if isinstance(v, str) and date_pattern.match(v):
                            try:
                                dct[k] = datetime.fromisoformat(v)
                            except ValueError:
                                pass
                    return dct

                # Load json file content using custom hook for parsing iso format strings into datetime instance
                content = json.load(f, object_hook=datetime_parser)
            else:
                raise ValueError(f'Unsupported file type {path}')

            return content

    def justify_tests(self) -> None:  # noqa: PLR0912, PLR0915
        """
        Updates loaded test with justifications.

        :note:
            Supports two matching strategies for subtests based on the loaded execution data version:

            - v2.9.0+: matches subtests directly using the unique `num` key.
            - <= v2.8.1: falls back to first-unconsumed order matching.
        """
        test_ids = set()
        # link with justification taken from issues
        if (self._issues is not None) and (self._tests is not None):
            for tests in self._tests.values():
                for test in tests:
                    test_flags = test.get('flags', [])
                    test_issues = []
                    # list of justifications - there can be several failures in one test
                    justifications = []
                    # list of dict containing bug ID, bug comment, (sub)test result, issue list link
                    issues_details = []

                    for issues in self._issues.values():
                        if issues['run']['level'] != test['level']:
                            continue

                        consumed_subtest_indices = set()  # tracker for used subtest indices (used for <= v2.8.1)

                        for issue in (
                            issues['errors']
                            + issues['failures']
                            + issues['expected_failures']
                            + issues['unexpected_successes']
                        ):
                            if issue['test'] != test['test_id']:
                                continue

                            # If the test has an execution ID, check that it matches the issue's execution ID
                            # ('' is the default value for artifacts created before v2.10.0)
                            if test['execution_id'] != '' and issue['execution_id'] != test['execution_id']:
                                continue

                            test_issues.append(issue)

                            justified = issue['justified'].lower().strip() == 'yes'
                            justifications.append(justified)

                            issue_list_link = issue.get('subtest_uuid', issue['test_uuid'])
                            issue_result = 'JUSTIFIED' if justified else issue['result']

                            detail = {'link': issue_list_link, 'result': issue_result}
                            if bug_id := issue.get('bug-id'):
                                bug_html_link = self._apply_bugtraq(bug_id)
                                detail['bug_id'] = bug_id
                                detail['bug_html_link'] = bug_html_link
                                issue['bug_html_link'] = bug_html_link

                            if comment := issue['comment']:
                                detail['comment'] = comment

                            issues_details.append(detail)
                            issue_has_subtest_num = 'num' in issue  # `num` added in v2.9.0

                            for i, subtest in enumerate(test['subtests']):
                                subtest_result = subtest.get('result')

                                if subtest_result not in ('FAILED', 'ERRORED'):
                                    continue
                                if subtest['subtest_uuid'] != issue.get('subtest_uuid'):
                                    continue

                                is_match = (
                                    subtest.get('num') == issue.get('num')
                                    if issue_has_subtest_num
                                    else i not in consumed_subtest_indices
                                )

                                if is_match:
                                    if not issue_has_subtest_num:
                                        consumed_subtest_indices.add(i)
                                    if justified:
                                        subtest['result'] = 'JUSTIFIED'
                                    break

                    if test['comment']:
                        test['test_comment'] = test['comment']

                    if Flag.ROOT_FAILURE_MASKS_SUBTEST_ERROR in test_flags:
                        # Remove flag and reevaluate overall result by subtests results if all root issues are justified
                        all_root_issues_justified = all(
                            i['justified'].lower().strip() == 'yes' for i in test_issues if i['sub-test'] is None
                        )
                        if all_root_issues_justified:
                            test['flags'].remove(Flag.ROOT_FAILURE_MASKS_SUBTEST_ERROR)
                            subtest_results = [str(st.get('result')) for st in test['subtests']]
                            test['result'] = evaluate_result(subtest_results)
                    elif test['subtests']:
                        subtest_results = [str(st.get('result')) for st in test['subtests']]
                        test['result'] = evaluate_result(subtest_results)
                    elif justifications and all(justifications):
                        test['result'] = 'JUSTIFIED'

                    test['issues_details'] = issues_details

                    # Two executions of same tests
                    if test['test_uuid'] in test_ids:
                        self._tests_with_multiple_execution.add(test['test_uuid'])

                    test_ids.add(test['test_uuid'])

            self._handle_multiple_executions()
            self._justification_executed = True

    def _handle_multiple_executions(self) -> None:
        """
        Handle overall result of tests with multiple executions and update issue anchors.
        """
        if not self._tests_with_multiple_execution:
            return

        all_tests = [test for tests in self._tests.values() for test in tests]
        for multiple_executed_test_uuid in self._tests_with_multiple_execution:
            multiple_executed_tests = [t for t in all_tests if t['test_uuid'] == multiple_executed_test_uuid]
            executions = []

            # Use copy of first test as a root
            root_test = deepcopy(multiple_executed_tests[0])
            root_test['flags'].append(Flag.MULTIPLE_TEST_EXECUTIONS)
            root_test['issues_details'] = []
            root_test['subtests'] = []

            # Hide all tests and add their issues to root test issues
            for test in multiple_executed_tests:
                test['flags'].append(Flag.HIDDEN)
                test['flags'].append(Flag.MULTIPLE_TEST_EXECUTIONS)
                for detail in test['issues_details']:
                    detail['link'] = detail['link'] + test['execution_id']
                    root_test['issues_details'].append(detail)
                executions.append(test)
                for subtest in test['subtests']:
                    subtest_ = deepcopy(subtest)
                    subtest_['execution_id'] = test['execution_id']
                    root_test['subtests'].append(subtest_)

            # NOT-EXECUTED (dry run) executions say nothing about the result, _strict_policy would make them PASSED
            executed_results = [test['result'] for test in executions if test['result'] != 'NOT-EXECUTED']
            root_test['result'] = (
                evaluate_result(executed_results, CoveragePolicy.STRICT) if executed_results else 'NOT-EXECUTED'
            )
            root_test['executions'] = executions

            if 'multiple_executed_tests' not in self._tests:
                self._tests['multiple_executed_tests'] = []

            self._tests['multiple_executed_tests'].append(root_test)

        # uuid is same for all executions, we need to use execution id to distinguish issues
        categories = ('errors', 'failures', 'expected_failures', 'unexpected_successes')
        for file_issues in self._issues.values():
            for category in categories:
                for issue in file_issues.get(category, []):
                    if issue.get('test_uuid') in self._tests_with_multiple_execution:
                        exec_id = issue.get('execution_id', '')
                        uuid = issue.get('subtest_uuid', issue.get('test_uuid'))
                        issue['anchor'] = f'{uuid}{exec_id}'

    def _apply_bugtraq(self, text: str) -> str:
        """
        Transforms plain bug ID text into HTML links based on bugtraq spec.

        :param text: bug ID
        :return: HTML link if bug trackers are loaded, else original bug ID
        """
        if not text or not self._bug_trackers:
            return text

        processed_text = text
        for tracker in self._bug_trackers:
            if tracker['log_link_regex']:
                link_matches = re.findall(tracker['log_link_regex'], processed_text)
                for link_text in link_matches:
                    id_match = re.search(tracker['log_regex'], link_text)
                    if id_match:
                        bug_id = id_match.group(1) if id_match.groups() else id_match.group(0)
                        target_url = tracker['url'].replace('%BUGID%', bug_id)
                        html_link = f'<a href="{target_url}" target="_blank">{link_text}</a>'
                        processed_text = processed_text.replace(link_text, html_link)
            else:

                def replace_match(match):
                    full_match = match.group(0)
                    bug_id = match.group(1) if match.groups() else full_match
                    target_url = tracker['url'].replace('%BUGID%', bug_id)
                    return f'<a href="{target_url}" target="_blank">{full_match}</a>'

                processed_text = re.sub(tracker['log_regex'], replace_match, processed_text)

        return processed_text

    def _append_requirement(self, req_id: str, out_of_scope_reason: str | None = None) -> None:
        """
        Append requirement to list of requirements.
        If it's duplicity, update out of scope state or do nothing.
        """
        # new requirement
        if req_id not in self._requirements:
            self._requirements[req_id] = out_of_scope_reason

        # requirement exists and we got new out of scope reason
        elif self._requirements.get(req_id) is None and out_of_scope_reason is not None:
            self._requirements[req_id] = out_of_scope_reason

    def load_requirements_list(self, requirements: list[str]) -> None:
        """
        Loads requirements.

        :param requirements: list of requirements
        """
        for req_id in requirements:
            self._append_requirement(req_id, None)

    def load_out_of_scope_requirements_list(self, requirements: list[str]) -> None:
        """
        Loads out of scope requirements.

        :param requirements: list of out of scope requirements
        """
        for req_id in requirements:
            self._append_requirement(req_id, '')  # requirement is out of scope, but reason is unknown

    def load_requirements(self, path: str | Path) -> None:
        """
        Loads requirements from file.

        :param path: path to requirements file
        """
        requirements = self._load(path)

        for req_id, data in requirements.items():
            reason = data['out-of-scope'] if 'out-of-scope' in data else None
            self._append_requirement(req_id, reason)

    @overload
    def load_tests(self, path: str | Path, report_path: str | Path = '', /) -> None: ...

    @overload
    def load_tests(self, *args: str | Path) -> None: ...

    def load_tests(self, *args: str | Path) -> None:
        """
        Loads serialized tests file and store path to their html report

        Accepts variable number of arguments where:
        - Odd arguments (1st, 3rd...) are paths to test files.
        - Even arguments (2nd, 4th...) are paths to html reports.

        Example:
            load_tests("run1.json", "run1.html", "run2.json", "run2.html")

        :param path: path to the test file
        :param report_path: path to the test html report file
        """
        if self._justification_executed:
            raise RuntimeError('Another tests cannot be loaded after justification.')

        for i in range(0, len(args), 2):
            path = str(args[i])
            report_path = str(args[i + 1] if i + 1 < len(args) else '')

            tests_list = self._load(path)
            execution_id = ''

            # Backward compatibility (old test artifacts were containing list of test result directly,
            # now is the list wrapped as a 'tests' key dict value)
            if 'tests' in tests_list:
                # Execution ID was added in v2.10.0, keep backward compatibility using empty string as a default value.
                execution_id = tests_list.get('run', {}).get('execution-id', '')
                tests_list = tests_list['tests']

            for test in tests_list:
                test['html_report_path'] = report_path
                test['execution_id'] = execution_id

                # Backward compatibility (since v2.10.0 `test_uuid` is the unique identifier)
                if 'test_uuid' not in test:
                    test['test_uuid'] = f'{test["test_id"]}_{test["level"]}'

                    if subtests := test['subtests']:
                        for subtest in subtests:
                            st_id = subtest['subtest_id'] = str(subtest['id'])
                            subtest['subtest_uuid'] = f'{st_id.replace(" ", "")}_{test["level"]}'

                # Backward compatibility (EMPTY result was replaced by NOT-EXECUTED)
                if test['result'] == 'EMPTY':
                    test['result'] = 'NOT-EXECUTED'

                # Map flags to ENUM value
                test['flags'] = [Flag[item.split('.', 1)[-1]] for item in test['flags']] if 'flags' in test else []

            self._tests[path] = tests_list

    @overload
    def load_issues(self, path: str | Path, /) -> None: ...

    @overload
    def load_issues(self, *paths: str | Path) -> None: ...

    def load_issues(self, *paths: str | Path) -> None:
        """
        Loads serialized issues file(s).

        Accepts variable number of paths as arguments.

        :param paths: path(s) to the file(s)
        """
        if self._justification_executed:
            raise RuntimeError('Another issues cannot be loaded after justification.')

        for path in paths:
            path = str(path)  # noqa: PLW2901
            issues = self._load(path)

            # Backward compatibility, since v2.10 EXPECTED FAILURE and UNEXPECTED SUCCESS results are part of issues
            if 'expected_failures' not in issues:
                issues['expected_failures'] = []
            if 'unexpected_successes' not in issues:
                issues['unexpected_successes'] = []

            execution_id = issues['run'].get('execution-id', '')

            # Update issues comment newline symbols
            for issue in (
                issues['errors'] + issues['failures'] + issues['expected_failures'] + issues['unexpected_successes']
            ):
                issue['execution_id'] = execution_id

                if '\n' in issue['comment']:
                    # Comment in yaml is written in double quotes
                    issue['comment'] = issue['comment'].replace('\n', '<br />')
                elif r'\n' in issue['comment']:
                    # Comment in yaml is written in single quotes
                    issue['comment'] = issue['comment'].replace(r'\n', '<br />')

                # Backward compatibility (since v2.10.0 `test_uuid` is the unique identifier)
                if 'test_uuid' not in issue:
                    level = issues['run']['level']
                    issue['test_uuid'] = f'{issue["test"]}_{level}'
                    if subtest := issue['sub-test']:
                        issue['subtest_uuid'] = f'{subtest.replace(" ", "")}_{level}'

            self._issues[path] = issues

    def load_features(self, path: str | Path) -> None:
        """
        Loads serialized feature list

        :param path: path to the file
        """
        features = self._load(path)
        for features_list in features.values():
            for feature in features_list:
                for feature_data in feature.values():
                    feature_out_of_scope = False
                    requirements = list(feature_data.get('link', {}).keys())
                    if requirements == []:
                        feature_out_of_scope = True
                    else:
                        for requirement in requirements:
                            if requirement in self._requirements.keys():
                                if self._requirements[requirement] is not None:
                                    feature_out_of_scope = True
                                else:
                                    feature_out_of_scope = False
                                    break
                            else:
                                feature_out_of_scope = False
                                break

                    feature_data['oos'] = feature_out_of_scope

        self._features = features

    def load_bugtraq(self, path: str | Path) -> None:
        """
        Loads bugtraq configuration file (INI format).

        :param path: path to the file
        """
        path = str(path)
        print(f'... loading bugtraq config {path}')

        config = configparser.ConfigParser(interpolation=None)
        config.read(path, encoding='utf-8')

        for section in config.sections():
            match = re.match(r'bugtraq\s+"([^"]+)"', section)
            if match:
                # parse mandatory keys
                url = config.get(section, 'url', fallback='').strip()
                logregex = config.get(section, 'logregex', fallback='').strip('"\'').replace('\\\\', '\\')

                if not url or not logregex:
                    print(f"Warning: Section [{section}] is missing mandatory 'url' or 'logregex'. Skipping.")
                    continue

                # parse loglinkregex
                loglinkregex = config.get(section, 'loglinkregex', fallback=None)
                if loglinkregex:
                    loglinkregex = loglinkregex.strip('"\'').replace('\\\\', '\\')

                # parse projects
                projects_str = config.get(section, 'projects', fallback=None)
                if projects_str:
                    proj_list = [p.strip() for p in projects_str.split(',') if p.strip()]

                    proj_regex_group = f'(?:{"|".join(proj_list)})'

                    logregex = logregex.replace('%PROJECT%', proj_regex_group)
                    if loglinkregex:
                        loglinkregex = loglinkregex.replace('%PROJECT%', proj_regex_group)

                self._bug_trackers.append({'url': url, 'log_regex': logregex, 'log_link_regex': loglinkregex})

    def _write_file(self, name: str, path: str, content: str, is_justified_record=False) -> None:
        """
        Writes content to the given filename

        :param name: name of the file
        :param path: path to the file
        :param content: content of the file
        :param is_justified_report: defines if written file is regeneration of test record
        """
        dir_name = os.path.dirname(os.path.abspath(path))

        if not os.path.exists(dir_name):
            os.makedirs(dir_name)

        with open(path, 'w', encoding='utf-8') as f:
            f.write(content)

        self._outputs.append((name, path, True, is_justified_record))
        print(f'... created output {path}')

    def _collect_requirements(self, testsuite: dict) -> list[tuple[str, str | None]]:
        """
        Collects all requirements mentioned in the testsuite

        :param testsuite: testsuite to process
        :return: list of collected requirements from test suite
        """
        requirements = set()

        # extract all requirements from the test-suite mentions
        for test_run in testsuite.values():
            for test in test_run:
                for req in test['requirements']:
                    requirements.add((req, None))

        # add requirements from the full list of requirements if they are not already in there
        for req, data in self._requirements.items():
            if not any(r[0].startswith(req) for r in requirements):
                requirements.add((req, data))

        return natsorted(
            list(requirements), key=lambda req: ' '.join(f'{chunk:>010}' for chunk in re.split(r'-|_|\s', req[0]))
        )

    def _collect_summary(self, testsuite: dict) -> Summary:
        """
        Collects summary about the testsuite

        :param testsuite: testsuite to process
        :return: test suite summary
        """
        summary = Summary()

        for test_run in testsuite.values():
            for test in test_run:
                if Flag.HIDDEN in test['flags']:
                    continue

                level = test['level']
                result = test['result'].strip().upper()
                summary.results += result

                if level not in summary.levels:
                    summary.levels[level] = {'execution': {}, 'tests': 0}

                summary.levels[level]['tests'] += 1

                if 'execution' in test['tags']:
                    for execution in test['tags']['execution']:
                        if execution not in summary.execution:
                            summary.execution[execution] = 0

                        if execution not in summary.levels[level]['execution']:
                            summary.levels[level]['execution'][execution] = 0

                        summary.execution[execution] += 1
                        summary.levels[level]['execution'][execution] += 1

        # add missing executions with 0 number of tests
        for execution in summary.execution:
            for level in summary.levels:
                if execution not in summary.levels[level]['execution']:
                    summary.levels[level]['execution'][execution] = 0

        return summary

    def _add_index_link(self, path: str) -> None:
        """
        Add link to index page into every generated file.

        :param path: index path
        """
        for _, file_path, is_generated, _ in self._outputs:
            if is_generated:
                with open(file_path, encoding='utf-8') as file:
                    content = file.read()

                content = content.replace('href="#index"', f'href="{rel_path(file_path, path)}"')

                with open(file_path, 'w', encoding='utf-8') as file:
                    file.write(content)

    def _add_test_run_report_path_to_issues(self) -> None:
        """
        Add key with test result html report path to every issue dict
        """
        test_to_html_report_path = {}
        fallback_to_html_report_path = {}

        for source_key, tests in self._tests.items():
            if source_key == 'multiple_executed_tests':
                continue

            for test in tests:
                report_path = test['html_report_path']
                relative_path = rel_path(self._issue_list_path, report_path) if report_path != '' else ''  # ty: ignore[invalid-argument-type]
                test_to_html_report_path[(test['test_uuid'], test.get('execution_id', ''))] = relative_path
                fallback_to_html_report_path[test['test_uuid']] = relative_path

        for file_issues in self._issues.values():
            for result in ('errors', 'failures', 'expected_failures', 'unexpected_successes'):
                for issue in file_issues[result]:
                    key = (issue['test_uuid'], issue.get('execution_id', ''))
                    issue['html_report_path'] = test_to_html_report_path.get(
                        key, fallback_to_html_report_path.get(issue['test_uuid'], '')
                    )

    def print_requirements_summary(
        self,
        path: str | Path,
        name: str = 'Requirements Coverage Summary',
        preamble: Sequence[str | os.PathLike[str]] | os.PathLike[str] | str | None = None,
        evaluation_policy: CoveragePolicy | Callable[[list[str]], str] = CoveragePolicy.STRICT,
    ) -> None:
        """
        Prints requirements summary report.

        :param path: where to store the output file
        :param name: name of the produced report used in title
        :param preamble: path or multiple paths to the HTML document to be used as a document preamble
        :param evaluation_policy: policy used for evaluating requirement result
        """
        print('... creating requirements summary')

        path = str(path)
        formater = HtmlReqSummaryOutput(preamble=preamble)
        issue_list_path = rel_path(path, self._issue_list_path) if (self._issue_list_path is not None) else None
        test_plan_paths = {level: rel_path(path, plan_path) for level, plan_path in self._test_plan_paths.items()}

        output = formater.print(
            name=name,
            testsuite=self._tests,
            requirements=self._collect_requirements(self._tests),
            summary=self._collect_summary(self._tests),
            issue_list_path=issue_list_path,
            test_plan_paths=test_plan_paths,
            user_data=self._user_data,
            evaluation_policy=evaluation_policy,
        )
        self._write_file(name, path, output)

    def print_user_stories_summary(
        self,
        path: str | Path,
        name: str = 'User stories Coverage Summary',
        preamble: Sequence[str | os.PathLike[str]] | os.PathLike[str] | str | None = None,
    ) -> None:
        """
        Prints user stories summary report from list of doorstop user stories.

        :param path: where to store the output file
        :param name: name of the produced report used in title
        :param preamble: path or multiple paths to the HTML document to be used as a document preamble
        """
        try:
            from .outputs.html_user_stories_summary import HtmlUserStoriesSummaryOutput  # noqa: PLC0415
        except ImportError as ex:
            raise ImportError(f'Missing pip dependencies. Reason: {ex}')

        print('... creating user stories summary')

        path = str(path)
        formater = HtmlUserStoriesSummaryOutput(preamble=preamble)
        issue_list_path = rel_path(path, self._issue_list_path) if (self._issue_list_path is not None) else None
        test_plan_paths = {level: rel_path(path, plan_path) for level, plan_path in self._test_plan_paths.items()}

        output = formater.print(
            name=name,
            testsuite=self._tests,
            user_stories=self._user_stories,
            summary=self._collect_summary(self._tests),
            issue_list_path=issue_list_path,
            test_plan_paths=test_plan_paths,
            user_data=self._user_data,
        )
        self._write_file(name, path, output)

    def print_test_summary(
        self,
        path: str | Path,
        name: str = 'Test Summary Report',
        preamble: Sequence[str | os.PathLike[str]] | os.PathLike[str] | str | None = None,
    ) -> None:
        """
        Prints test summary report.

        :param path: where to store the output file
        :param name: name of the produced report used in title
        :param preamble: path or multiple paths to the HTML document to be used as a document preamble
        """
        print('... creating test summary')

        path = str(path)
        self._test_summary_path = path
        formater = HtmlTestSummaryOutput(preamble=preamble)
        issue_list_path = rel_path(path, self._issue_list_path) if (self._issue_list_path is not None) else None
        test_plan_paths = {level: rel_path(path, plan_path) for level, plan_path in self._test_plan_paths.items()}

        def _update_test_paths(test_data: dict) -> dict:
            updated = {
                **test_data,
                'html_report_path': rel_path(path, test_data['html_report_path'])
                if test_data.get('html_report_path')
                else '',
            }
            if 'executions' in test_data:
                updated['executions'] = [
                    {
                        **exec_test,
                        'html_report_path': rel_path(str(path), exec_test['html_report_path'])
                        if exec_test.get('html_report_path')
                        else '',
                    }
                    for exec_test in test_data['executions']
                ]
            return updated

        # Update path to test run report to relative one
        updated_tests = {k: [_update_test_paths(test) for test in tests] for k, tests in self._tests.items()}

        output = formater.print(
            name=name,
            testsuite=updated_tests,
            summary=self._collect_summary(self._tests),
            issue_list_path=issue_list_path,
            test_plan_paths=test_plan_paths,
            user_data=self._user_data,
        )
        self._write_file(name, path, output)

    def print_test_plan(
        self,
        path: str | Path,
        name: str = 'Test Plan',
        preamble: Sequence[str | os.PathLike[str]] | os.PathLike[str] | str | None = None,
        level: tuple[str, ...] | str | None = None,
    ) -> None:
        """
        Prints test summary plan.formater

        :param path: where to store the output file
        :param name: name of the produced report used in title
        :param preamble: path or multiple paths to the HTML document to be used as a document preamble
        :param level: level to filter the tests
        """
        print('... creating test plan')

        path = str(path)

        if isinstance(level, (list, set, tuple, frozenset)):
            levels = level
        elif isinstance(level, str):
            levels = (level,)
        else:
            levels = None

        if levels is not None:
            for lev in levels:
                self._test_plan_paths[lev] = path
        else:
            self._test_plan_paths['_'] = path

        formater = HtmlTestPlanOutput(preamble=preamble, path=path)
        output = formater.print(name=name, testsuite=self._tests, levels=levels, user_data=self._user_data)
        self._write_file(name, path, output)

    def print_issue_list(
        self,
        path: str | Path,
        name: str = 'List of Issues',
        preamble: Sequence[str | os.PathLike[str]] | os.PathLike[str] | str | None = None,
    ) -> None:
        """
        Prints list of issues with justifications.

        :param path: path where the file shall be created
        :param name: name of the output file
        :param preamble: path or multiple paths to the HTML document to be used as a document preamble
        """
        print('... creating issue list')

        path = str(path)
        self._issue_list_path = path
        formater = HtmlIssueListOutput(preamble=preamble, path=path)
        self._add_test_run_report_path_to_issues()
        test_plan_paths = {level: rel_path(path, plan_path) for level, plan_path in self._test_plan_paths.items()}

        output = formater.print(
            name=name, issues=self._issues, test_plan_paths=test_plan_paths, user_data=self._user_data
        )
        self._write_file(name, path, output)

    def print_feature_summary(
        self,
        path: str | Path,
        name: str = 'Summary of Features',
        preamble: Sequence[str | os.PathLike[str]] | os.PathLike[str] | str | None = None,
        evaluation_policy: CoveragePolicy | Callable[[list[str]], str] = CoveragePolicy.STRICT,
        disable_progress_bars: bool = True,
    ) -> None:
        """
        Prints summary of features with related tests

        :param path: path where the file shall be created
        :param name: name of the output file
        :param preamble: path or multiple paths to the HTML document to be used as a document preamble
        :param evaluation_policy: policy used for evaluating feature result
        :param disable_progress_bars: if True progress bars will be disabled
        """
        if not self._features:
            raise RuntimeError('No features have been uploaded, a feature summary cannot be generated.')

        print('... creating feature summary')

        issue_list_path = rel_path(str(path), self._issue_list_path) if (self._issue_list_path is not None) else None
        test_summary_path = (
            rel_path(str(path), self._test_summary_path) if (self._test_summary_path is not None) else None
        )
        path = str(path)
        self._feature_list_path = path
        formater = HtmlFeatureSummaryOutput(preamble=preamble, path=path)
        test_plan_paths = {level: rel_path(path, plan_path) for level, plan_path in self._test_plan_paths.items()}
        output = formater.print(
            name=name,
            features=self._features,
            testsuite=self._tests,
            test_plan_paths=test_plan_paths,
            issue_list_path=issue_list_path,
            test_summary_path=test_summary_path,
            evaluation_policy=evaluation_policy,
            disable_progress_bars=disable_progress_bars,
        )
        self._write_file(name, path, output)

    def add_index_link(self, path: str | Path, name: str) -> None:
        """
        Adds not generated file link to index page.

        :param path: path to the file
        :param name: name of the file that will be displayed on index page
        """
        path = str(path)
        self._outputs.append((name, path, False, False))
        print(f'... added index page file {path}')

    def print_index(
        self,
        path: str | Path,
        name: str = 'Index',
        preamble: Sequence[str | os.PathLike[str]] | os.PathLike[str] | str | None = None,
    ) -> None:
        """
        Prints index file for the generated files

        :param path: path where the file shall be created
        :param name: name of the output file
        :param preamble: path or multiple paths to the HTML document to be used as a document preamble
        """
        path = str(path)
        formater = HtmlIndexOutput(preamble=preamble)
        file_list = []

        for file_name, file_path, _, is_justified_record in self._outputs:
            if not is_justified_record:
                file_list.append((file_name, rel_path(path, file_path)))

        output = formater.print(name, file_list)
        self._add_index_link(path)
        self._write_file(name, path, output)

    def print_justified_record(self, tests_path: str, output_path: str) -> None:
        """
        Regenerate test record with updated results after justification
        :param tests_path: path to json/yaml tests file
        :param output_path: path to regenerated file
        """
        print('... creating justified record')

        if tests_path not in self._tests:
            raise RuntimeError(
                f"Given tests ({tests_path}) weren't loaded before justified record print. "
                'They must be loaded before this operation.'
            )

        raw_data = self._load(tests_path)
        summary = Summary()

        for test in self._tests[tests_path]:
            summary.results += test['result']

        output = HtmlResultOutput(path=output_path)
        rendered = output.print(
            env_info=raw_data['run'].get('env-info', None),
            user_data=raw_data['run']['user-data'],
            result=self._prepare_test_data_for_template(self._tests[tests_path], raw_data),
            summary=summary,
            justified_record=True,
        )

        self._write_file('', output_path, rendered, True)

        # Update tests link to html report
        for test in self._tests[tests_path]:
            test['html_report_path'] = output_path

    def _prepare_test_data_for_template(self, flat_data: list, raw_data: dict):  # noqa: PLR0912
        """
        Helper method to convert loaded tests into BRunhildaTestResult format
        Needed for correct parsing into HTML test record template

        :param flat_data: loaded test data from json/yaml file
        :param raw_data: raw data
        """
        converted_result = {'testcases': {}}
        case_id = 0  # unique ID in case raw_data doesn't contain 'test-cases'

        for test in flat_data:
            case_name = test['case']

            if case_name not in converted_result['testcases']:
                converted_result['testcases'][case_name] = {
                    'name': case_name,
                    'time': 0.0,  # will be retroactively adjusted
                    'description': '',  # will be retroactively adjusted
                    'tests': [],
                    'passed': 0,
                    'errored': 0,
                    'failed': 0,
                    'skipped': 0,
                    'justified': 0,
                    'not_executed': 0,
                    'expected_failures': 0,
                    'unexpected_successes': 0,
                    'id': case_id,  # will be retroactively adjusted
                }
                case_id += 1

            ctx = converted_result['testcases'][case_name]

            raw_res = test.get('result', 'NOT-EXECUTED').upper()

            test_obj = {
                'name': test.get('test_id', 'unknown').split('.')[-1],
                'test_uuid': test.get('test_uuid', ''),
                'result': raw_res,
                'time': test.get('duration', 0.0),
                'skip_reason': test.get('comment')[0] if raw_res == 'SKIPPED' and test.get('comment') else '',
                'description': test.get('description', ''),
                'steps': test.get('steps', []),
                'subtests': test.get('subtests', []),
                'output': test.get('output', ''),
                'errors': test.get('errors', []),
                'extra': test.get('extra', []),
                'flags': test.get('flags', []),
            }

            if test_obj['subtests']:
                stats = {}
                for st in test_obj['subtests']:
                    st_res = st.get('result', 'NOT-EXECUTED').lower()
                    stats[st_res] = stats.get(st_res, 0) + 1
                test_obj['subtests_stats'] = stats

            ctx['tests'].append(test_obj)

            if raw_res == 'PASSED':
                ctx['passed'] += 1
            elif raw_res == 'FAILED':
                ctx['failed'] += 1
            elif raw_res == 'ERRORED':
                ctx['errored'] += 1
            elif raw_res == 'SKIPPED':
                ctx['skipped'] += 1
            elif raw_res == 'EXPECTED-FAILURE':
                ctx['expected_failures'] += 1
            elif raw_res == 'UNEXPECTED-SUCCESS':
                ctx['unexpected_successes'] += 1
            elif raw_res == 'JUSTIFIED':
                ctx['justified'] += 1
            elif raw_res == 'NOT-EXECUTED':
                ctx['not_executed'] += 1

        if 'test-cases' in raw_data:
            # Update test cases description, ID and time from raw data
            for test_case in raw_data['test-cases']:
                if test_case['name'] in converted_result['testcases']:
                    converted_result['testcases'][test_case['name']]['description'] = test_case['description']
                    converted_result['testcases'][test_case['name']]['time'] = test_case['time']
                    converted_result['testcases'][test_case['name']]['id'] = test_case['id']

        return converted_result
