from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.case import TestCase
from unittest.suite import TestSuite

from typing_extensions import override

from .loader import iter_suite
from .outputs.html_result_output import HtmlResultOutput
from .outputs.junit_result_output import JUnitResultOutput
from .result import NOT_EXECUTED, BRunhildaTestResult
from .util.id_generator import generate_execution_id

__unittest = True


class BRunhilda(unittest.TextTestRunner):
    """
    A test runner class that displays results in textual form.
    It prints out the names of tests as they are run, errors as they
    occur, and a summary of the results at the end of the test run.
    """

    suite_run_end_separator = ' END OF SUITE RUN '.center(70, '~')

    @override
    def __init__(
        self,
        stream=sys.stderr,
        descriptions=True,
        verbosity=1,
        failfast=False,
        buffer=False,
        warnings=None,
        name='',
        dut='',
        extra_data_output='extra',
        user_data: dict[str, str] | None = None,
        execution_id: str | None = None,
    ):  # ty: ignore[invalid-method-override]
        super().__init__(
            stream=stream,
            descriptions=descriptions,
            verbosity=verbosity,
            failfast=failfast,
            buffer=buffer,
            warnings=warnings,
        )
        self._name = name
        self._dut = dut
        self._user_data = user_data
        self._extra_data_output = extra_data_output

        if execution_id is None:
            execution_id = generate_execution_id()

        self._execution_id = execution_id

    @property
    def name(self) -> str:
        return self._name

    @property
    def dut(self) -> str:
        return self._dut

    @property
    def user_data(self) -> dict[str, str] | None:
        return self._user_data

    @property
    def extra_data_output(self) -> str:
        return self._extra_data_output

    @override
    def run(self, test: TestSuite | TestCase) -> BRunhildaTestResult:
        """
        Run the given test case or test suite.

        :param test: test suite or case to be run
        :return: test result
        """
        result = super().run(test)
        self._print_detailed_stats(result)  # ty: ignore[invalid-argument-type]
        return result  # type: ignore

    def dryrun(self, suite: TestSuite) -> BRunhildaTestResult:
        """
        Executes a dry run of the test suite. Creates the same artifacts as a normal run but without
        actually executing the tests.

        :param suite: test suite
        :return: test result
        """
        result = self._makeResult()
        result.startTestRun()

        for test in iter_suite(suite):
            result.startTest(test)
            result._last_result = NOT_EXECUTED  # override since we do not execute the test
            result.stopTest(test)

        result.stopTestRun()
        return result

    def _print_detailed_stats(self, result: BRunhildaTestResult) -> None:
        """
        Print detailed statistics of results subtests.

        :param result: case/suite result
        """
        infos_tests = {
            'PASSED': 0,
            'FAILED': 0,
            'ERRORED': 0,
            'SKIPPED': 0,
            'EXPECTED-FAILURE': 0,
            'UNEXPECTED-SUCCESS': 0,
            'NOT-EXECUTED': 0,
        }

        infos_subtests = {
            'PASSED': 0,
            'FAILED': 0,
            'ERRORED': 0,
            'SKIPPED': 0,
            'EXPECTED-FAILURE': 0,
            'UNEXPECTED-SUCCESS': 0,
            'NOT-EXECUTED': 0,
        }

        for testcase in result.results['testcases'].values():
            for test in testcase['tests']:
                infos_tests[test['result']] += 1
                if test['subtests']:
                    for subtest in test['subtests']:
                        infos_subtests[subtest['result']] += 1
                else:
                    infos_subtests[test['result']] += 1

        self.stream.writeln()
        self.stream.writeln('Tests stats:')
        for res, counter in infos_tests.items():
            self.stream.writeln(f'  {res}: {counter}')

        self.stream.writeln()
        self.stream.writeln('Subtests stats:')
        for res, counter in infos_subtests.items():
            self.stream.writeln(f'  {res}: {counter}')

        self.stream.writeln(self.suite_run_end_separator)
        self.stream.writeln()

    @override
    def _makeResult(self) -> BRunhildaTestResult:
        """
        Overridden method for creating test result.

        :return: formated test result
        """
        return BRunhildaTestResult(
            self.stream,
            self.descriptions,
            self.verbosity,
            self._name,
            self._dut,
            extra_data_path=self._extra_data_output,
            user_data=self._user_data,
            execution_id=self._execution_id,
        )

    def save_html_report(self, result: BRunhildaTestResult, output_path: str | Path):
        """
        Prints the HTML report of the result.

        :param result: result whose report will be printed
        :param output_path: printed report path
        """
        try:
            result.print(HtmlResultOutput(), str(output_path))
        except Exception as ex:
            print(ex)

    def save_junit_report(self, result: BRunhildaTestResult, output_path: str | Path):
        """
        Prints the jUnit report of the result.

        :param result: result whose report will be printed
        :param output_path: printed report path
        """
        try:
            result.print(JUnitResultOutput(), str(output_path))
        except Exception as ex:
            print(ex)

    def save_issues(self, result: BRunhildaTestResult, output_path: str | Path):
        """
        Serializes issues from the result.

        :param result: result whose report will be printed
        :param output_path: printed file path
        """
        try:
            result.serialize_issues(str(output_path))
        except Exception as ex:
            print(ex)

    def save_tests(self, result: BRunhildaTestResult, output_path: str | Path):
        """
        Serializes executed tests from the result.

        :param result: result whose report will be printed
        :param output_path: printed file path
        """
        try:
            result.serialize_tests(str(output_path))
        except Exception as ex:
            print(ex)
