from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, auto

from typing_extensions import Self

try:
    from typing import Literal
except ImportError:  # pragma: no cover
    from typing_extensions import Literal

Result = Literal[
    'PASSED',
    'FAILED',
    'ERRORED',
    'JUSTIFIED',
    'SKIPPED',
    'UNEXPECTED-SUCCESS',
    'EXPECTED-FAILURE',
    'NOT-EXECUTED',
    'NOT-COVERED',
    'OUT-OF-SCOPE',
]


class Flag(Enum):
    """
    Extra markers stored with a test in the json/yaml output and shown in the HTML reports.
    """

    #: Root assertion failed (result FAILED) after at least one sub-test ERRORED, so the ERRORED is hidden.
    ROOT_FAILURE_MASKS_SUBTEST_ERROR = auto()
    #: Test was executed more than once; set by `Reporter` during justification, do not add manually.
    MULTIPLE_TEST_EXECUTIONS = auto()
    #: Single execution merged into a multiple-execution root test and skipped by outputs; set by `Reporter`,
    #: do not add manually.
    HIDDEN = auto()


@dataclass(eq=True, unsafe_hash=True)
class TestsResultsSummary:
    """
    Dataclass representing summary of tests results.

    Contains number of passed, failed, ... tests.
    """

    passed: int = 0
    failed: int = 0
    errored: int = 0
    skipped: int = 0
    justified: int = 0
    expected_failures: int = 0
    unexpected_successes: int = 0
    not_executed: int = 0

    @property
    def total(self) -> int:
        return (
            self.passed
            + self.failed
            + self.errored
            + self.skipped
            + self.justified
            + self.expected_failures
            + self.unexpected_successes
            + self.not_executed
        )

    @property
    def pct_passed(self) -> float:
        return (self.passed / self.total * 100.0) if (self.total != 0) else 0.0

    @property
    def pct_failed(self) -> float:
        return (self.failed / self.total * 100.0) if (self.total != 0) else 0.0

    @property
    def pct_errored(self) -> float:
        return (self.errored / self.total * 100.0) if (self.total != 0) else 0.0

    @property
    def pct_skipped(self) -> float:
        return (self.skipped / self.total * 100.0) if (self.total != 0) else 0.0

    @property
    def pct_justified(self) -> float:
        return (self.justified / self.total * 100.0) if (self.total != 0) else 0.0

    @property
    def pct_expected_failures(self) -> float:
        return (self.expected_failures / self.total * 100.0) if (self.total != 0) else 0.0

    @property
    def pct_unexpected_successes(self) -> float:
        return (self.unexpected_successes / self.total * 100.0) if (self.total != 0) else 0.0

    @property
    def pct_not_executed(self) -> float:
        return (self.not_executed / self.total * 100.0) if (self.total != 0) else 0.0

    def __iadd__(self, result: Result | str) -> Self:
        """
        Add result to summary in-place.

        :param result: result that will be added to summary
        """
        res = str(result).upper().replace(' ', '-').replace('_', '-').strip()

        if res == 'PASSED':
            self.passed += 1
        elif res == 'ERRORED':
            self.errored += 1
        elif res == 'FAILED':
            self.failed += 1
        elif res == 'JUSTIFIED':
            self.justified += 1
        elif res == 'SKIPPED':
            self.skipped += 1
        elif res == 'EXPECTED-FAILURE':
            self.expected_failures += 1
        elif res == 'UNEXPECTED-SUCCESS':
            self.unexpected_successes += 1
        elif res in ['NOT-EXECUTED', 'EMPTY']:
            self.not_executed += 1
        else:
            raise ValueError(f'Unknown result "{res}".')

        return self

    def __add__(self, result: Result | str) -> Self:
        """
        Add result to summary.

        :param result: result that will be added to summary
        """
        return self.__iadd__(result)


@dataclass(eq=True, unsafe_hash=True)
class RequirementsResultSummary(TestsResultsSummary):
    """
    Dataclass representing summary of requirements results.
    This class is also used for representing summary of features results.
    """

    out_of_scope: int = 0
    not_covered: int = 0

    @property
    def total(self) -> int:
        return super().total + self.not_covered + self.out_of_scope

    @property
    def pct_out_of_scope(self) -> float:
        return (self.out_of_scope / self.total * 100.0) if (self.total != 0) else 0.0

    @property
    def pct_not_covered(self) -> float:
        return (self.not_covered / self.total * 100.0) if (self.total != 0) else 0.0

    def __iadd__(self, result: Result | str) -> Self:
        """
        Add result to summary in-place.

        :param result: result that will be added to summary
        """
        res = str(result).upper().replace(' ', '-').replace('_', '-').strip()

        if res == 'NOT-COVERED':
            self.not_covered += 1
            return self
        elif res == 'OUT-OF-SCOPE':
            self.out_of_scope += 1
            return self

        return super().__iadd__(res)

    def __add__(self, result: Result | str) -> Self:
        """
        Add result to summary.

        :param result: result that will be added to summary
        """
        return self.__iadd__(result)


class Summary:
    """
    Class representing summary of test run.
    """

    def __init__(self):
        self.results = TestsResultsSummary(0, 0, 0, 0, 0, 0, 0, 0)
        self.execution = {}
        self.levels = {}

    @property
    def result(self) -> Result:
        if self.results.errored > 0:
            # if there is at least one error -> error
            return 'ERRORED'
        elif (self.results.failed > 0) or (self.results.unexpected_successes > 0):
            # if there is at least one fail or unexpected success and no error -> fail
            return 'FAILED'
        elif (self.results.passed > 0) or (self.results.justified > 0) or (self.results.expected_failures > 0):
            # otherwise if there are passed, justified or expected failures -> passed
            return 'PASSED'
        elif self.results.skipped > 0:
            return 'SKIPPED'
        else:
            return 'NOT-EXECUTED'
