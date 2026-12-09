from __future__ import annotations

import base64
import datetime
import enum
import io
import os
import platform
import pprint
import re
import socket
import sys
import time
import unittest
from copy import deepcopy
from io import BytesIO
from typing import TYPE_CHECKING, Any, TextIO, cast

import colorama
import simplejson as json
import yaml
from PIL import Image
from typing_extensions import override

from .data import Flag, Result, Summary
from .parser import parse_description, parse_requirements, parse_steps, parse_tags
from .rel_path import rel_path
from .util.id_generator import generate_execution_id

try:
    from .__version__ import version as brunhilda_version
except ImportError:
    brunhilda_version = 'unknown'

if TYPE_CHECKING:
    import numpy

__unittest = True

PASSED = 'PASSED'
FAILED = 'FAILED'
ERRORED = 'ERRORED'
SKIPPED = 'SKIPPED'
JUSTIFIED = 'JUSTIFIED'
EXPECTED_FAILURE = 'EXPECTED-FAILURE'
UNEXPECTED_SUCCESS = 'UNEXPECTED-SUCCESS'
NOT_EXECUTED = 'NOT-EXECUTED'

_ENUM_REPR = re.compile(r'<([^:>]+):[^>]*>')  # <Cls.MEMBER: value> -> 'Cls.MEMBER'


def yaml_str_presenter(dumper, text):
    """Custom string presenter to dump multiline strings nicely"""
    try:
        if len(text.splitlines()) > 1:
            return dumper.represent_scalar('tag:yaml.org,2002:str', text, style='|')
    except TypeError:
        return dumper.represent_scalar('tag:yaml.org,2002:str', text)

    return dumper.represent_scalar('tag:yaml.org,2002:str', text)


class SafeReportDumper(yaml.SafeDumper):
    """
    YAML dumper for result files that only emits standard tags, so `yaml.safe_load` can read them back.

    Any type without a safe representer (enum members, custom objects) is written as its `str()`.
    """

    pass


SafeReportDumper.add_representer(str, yaml_str_presenter)
SafeReportDumper.add_multi_representer(
    object, lambda dumper, data: dumper.represent_scalar('tag:yaml.org,2002:str', str(data))
)


class CatchedStream:
    """
    Adds additional shared buffer stream to the given stream allowing
    to catch all stream outputs in the chronological order.
    """

    def __init__(self, stream: TextIO, buffer: TextIO):
        """
        :param stream: stream to catch
        :param buffer: instance of the buffer stream
        """
        self._buffer = buffer
        self.stream = stream

    def __getattr__(self, attr: str):
        """
        Allowes to act transparently as a stream substitution.
        """
        if attr in ('stream', '__getstate__'):
            raise AttributeError(attr)
        return getattr(self.stream, attr)

    def write(self, arg: str) -> int:
        """
        All stream writes are also written to the shared buffer.
        """
        self._buffer.write(arg)
        return self.stream.write(arg)

    def writeln(self, arg: str | None = None):
        """
        Original test runner uses custom decorator with `writeln` method,
        we have to implemented as well to keep compatible interface.
        """
        if arg:
            self._buffer.write(arg)

        self._buffer.write('\n')

        try:
            writeln_func = getattr(self.stream, 'writeln', None)
            if callable(writeln_func):
                writeln_func(arg)
            elif arg is not None:
                self.stream.write(arg)
                self.stream.write('\n')
        except Exception:
            pass


class BRunhildaTestResult(unittest.runner.TextTestResult):
    """
    Test result class produced by the BRunhilda test runner.
    """

    _renderers = None
    EMBEDDED_IMAGES = False  #: controls embeding images as base64

    @override
    def __init__(
        self,
        stream: Any,
        descriptions: bool,
        verbosity: int,
        name='',
        dut='',
        extra_data_path='./extra',
        user_data: dict[str, Any] | None = None,
        *,
        durations: int | None = None,
        execution_id: str | None = None,
    ):
        if sys.version_info >= (3, 12):
            super().__init__(stream, descriptions, verbosity, durations=durations)
        else:
            super().__init__(stream, descriptions, verbosity)
        self._errors_strings: list[str] = []
        self.stream_buffer = io.StringIO()
        setattr(self, 'stream', CatchedStream(stream, self.stream_buffer))
        self._tests: list[dict[str, Any]] = []
        self._issues: dict[str, Any] = {}
        self._requirements = set()
        self._extra_data_path = extra_data_path
        self._last_result: Result = NOT_EXECUTED
        self._name = name
        self._dut = dut
        self._user_data = dict(sorted(user_data.items())) if user_data else None
        self._summary = Summary()
        self._env_info = {
            'pyversion': sys.version,
            'system': platform.platform(),
            'hostname': socket.gethostname(),
            'name': self._name,
        }
        if execution_id is None:
            execution_id = generate_execution_id()
        self._execution_id: str = execution_id
        self._ddt_counter: dict[str, Any] = {'last_uuid': '', 'index': 1}
        self._test_metadata: dict[str, Any] = {}
        self._clean()

    @property
    def env_info(self) -> dict[str, str]:
        return self._env_info

    @property
    def summary(self) -> Summary:
        return self._summary

    @property
    def name(self) -> str:
        return self._name

    @property
    def user_data(self) -> dict[str, Any] | None:
        return self._user_data

    @property
    def dut(self) -> str:
        return self._dut

    @property
    def result(self):
        """
        Returns result of the whole test run.
        """
        return self._summary.result

    def _clean(self):
        self._stdout_backup = None
        self._stderr_backup = None
        self.total_execution_time = 0  # time to execute all tests
        self.suite_execution_time = 0  # time to execute tests in current test case class
        self.num_suites = 0
        self.num_tests = 0
        self.results = {
            'total': {},
            'testcases': {},
        }
        self._requirements.clear()
        self._tests.clear()
        self._issues = {'errors': [], 'failures': [], 'expected_failures': [], 'unexpected_successes': [], 'run': {}}
        self._summary = Summary()
        self._last_result = NOT_EXECUTED
        self.run_start_timestamp = datetime.datetime.now()

    def _process_test_extra(self, test: unittest.TestCase, test_id: str):
        """
        Process extra data of the given subtest and replaces it with the processed one.

        This is usefull when the extra data are images.

        :param test: test to be process
        :param test_id: id of the test
        """
        try:
            extra = self._process_extra_data(cast(Any, test).extra, test_id)
            del cast(Any, test).extra
            cast(Any, test).extra = extra
        except Exception:
            cast(Any, test).extra = []

    def _process_extra_data(self, extra: list, test_id: str) -> list[dict[str, Any]]:
        """
        Goes through the extra data list, renderers images to base64 or stores them to the filesystem.

        :param extra: extra data list
        :param test_id: ID of the current test
        :return: processed extra data
        """
        processed_extras = []

        for i, ex in enumerate(extra):
            img = self._render_img(ex)

            if isinstance(ex, str):
                processed_extras.append({'type': 'text', 'value': ex})
            elif img is not None:
                if self.EMBEDDED_IMAGES:
                    img_bytes = img[0] if isinstance(img[0], bytes) else img[0].tobytes()
                    processed_extras.append({'type': img[1], 'value': base64.b64encode(img_bytes).decode()})
                else:
                    path = self._store_img(test_id, img[0])
                    path = path.replace('\\', '/')
                    processed_extras.append({'type': 'image-reference', 'value': path})
            else:
                processed_extras.append({'type': 'text', 'value': pprint.pformat(ex, indent=2, width=120)})

        return processed_extras

    def _get_test_id(self, test: unittest.TestCase) -> str:
        """
        Gets test ID in the unified format

        :param test: test case whose ID will be get
        :return: test ID
        """
        test_id = test.id()
        return '.'.join(chunk for chunk in test_id.split('.') if chunk != test.__module__)

    def _get_subtest_ids(self, subtest: unittest.TestCase) -> tuple[str, str]:
        """
        Get subtests ID and UUID based on subtests params.

        :param subtest: subtest whose IDs will be get
        :return: subtest ID and subtest UUID
        """
        raw = _ENUM_REPR.sub(r"'\1'", subtest.id())
        subtest_id = raw.split('.', 1)[1]
        subtest_uuid = self._test_metadata['uuid'] + raw.split(' ', 1)[1].replace(' ', '')
        return subtest_id, subtest_uuid

    @classmethod
    def _render_img(cls, img, fmt='jpg', height=612) -> tuple[bytes | numpy.ndarray, str] | None:
        """
        Tries to create renderers for OpenCV, PIL and PyPlot images.

        :param img: image to be rendered
        :param fmt: format of the image
        :param height: height of the image
        :return: tuple of rendered image and mimetype
        """
        if not cls._renderers:
            cls._renderers = []
            # Try to create OpenCV image renderer
            try:
                import cv2  # noqa: PLC0415  # ty: ignore[unresolved-import]
                import numpy  # noqa: PLC0415

                def render_opencv(img, fmt='jpg'):
                    if not isinstance(img, numpy.ndarray):
                        return None

                    if img.shape[0] > height:
                        width = int(img.shape[1] * (height / img.shape[0]))
                        img = cv2.resize(img.copy(), (width, height), interpolation=cv2.INTER_CUBIC)

                    # Remove alpha channel if present and target output is jpeg
                    if len(img.shape) == 3 and img.shape[2] == 4 and fmt in ('jpeg', 'jpg'):  # noqa: PLR2004
                        img = img[:, :, :3]

                    retval, buf = cv2.imencode(f'.{fmt}', img)

                    if not retval:
                        return None

                    return buf, f'image/{fmt}'

                cls._renderers.append(render_opencv)
            except ImportError:
                pass

            # Try to create PIL image renderer
            try:

                def render_pil(img, fmt='jpg'):
                    if not callable(getattr(img, 'save', None)):
                        return None

                    output = BytesIO()
                    img_width, img_height = img.size

                    if img_height > height:
                        new_width = int(img_width * (height / img_height))
                        img = img.resize((new_width, height))

                    # if format is jpeg, convert to RGB to remove transparency
                    if fmt in ('jpeg', 'jpg'):
                        img = img.convert('RGB')

                    # PIL needs JPEG, JPG is not enough
                    if fmt == 'jpg':
                        fmt = 'jpeg'

                    img.save(output, format=fmt)
                    contents = output.getvalue()
                    output.close()

                    return contents, f'image/{fmt}'

                cls._renderers.append(render_pil)
            except ImportError:
                pass

            # Try to create PyPlot image renderer
            try:
                from io import BytesIO  # noqa: PLC0415

                def render_pyplot(img, fmt='png'):
                    if not callable(getattr(img, 'savefig', None)):
                        return None

                    output = BytesIO()
                    img.savefig(output, format=fmt)
                    contents = output.getvalue()
                    output.close()

                    return contents, f'image/{fmt}'

                cls._renderers.append(render_pyplot)
            except ImportError:
                pass

        # Trying renderers one by one
        for renderer in cls._renderers:
            res = renderer(img, fmt)

            if res is not None:
                return res

        return None

    def _store_img(self, filename: str, image: bytes | numpy.ndarray) -> str:
        """
        Stores image into extra data folder as an jpeg file

        :param filename: name of the file
        :param image: image bytes
        :return: path of saved image
        """
        invalid_path_characters = ("'", '"', '/', '\\', '?', '<', '>', ':', '|', '*')

        try:
            if not os.path.exists(self._extra_data_path):
                os.makedirs(self._extra_data_path)

            for char in invalid_path_characters:
                filename = filename.replace(char, '')

            filename = filename[:120]  # limit to 120 characters
            num = 0
            save_path = None

            while (save_path is None) or os.path.isfile(save_path):
                num += 1
                save_path = os.path.join(self._extra_data_path, f'{filename}-{num:03}.jpg')

            img_bytes = image if isinstance(image, bytes) else image.tobytes()

            im = Image.open(BytesIO(img_bytes))
            im.save(save_path, format='jpeg')
        except Exception:
            save_path = ''
        finally:
            return save_path

    def _get_ddt_uuid_index(self, uuid: str) -> int:
        if uuid == self._ddt_counter['last_uuid']:
            self._ddt_counter['index'] += 1
        else:
            self._ddt_counter = {'last_uuid': uuid, 'index': 1}

        return self._ddt_counter['index']

    @override
    def startTestRun(self):
        self._clean()
        super().startTestRun()

    @override
    def stopTestRun(self):
        super().stopTestRun()
        self.run_finish_timestamp = datetime.datetime.now()
        self._env_info['timestamp_start'] = self.run_start_timestamp
        self._env_info['timestamp_finish'] = self.run_finish_timestamp
        self._env_info['execution_time'] = self.total_execution_time

    @override
    def startTest(self, test: unittest.TestCase):
        """
        This method is called before execution of the given test.

        :param test: executed test
        """
        testcase_name = test.__class__.__name__
        # Check if the test case class name was already here,
        # if not we are starting execution of the new test case class.
        if testcase_name not in self.results['testcases']:
            self.results['testcases'][testcase_name] = {
                'timestamp': datetime.datetime.now(),
                'time': 0,
                'name': testcase_name,
                'description': parse_description(test.__class__.__doc__),
                'id': self.num_suites,
                'tests': [],
                'passed': 0,
                'skipped': 0,
                'failed': 0,
                'errored': 0,
                'expected_failures': 0,
                'unexpected_successes': 0,
                'justified': 0,
                'result': NOT_EXECUTED,
            }
            self.num_suites += 1
            self.suite_execution_time = 0

        self.test_start_time = time.perf_counter()
        self._errors_strings = []
        self.subtests: list[dict[str, Any]] = []
        self.skip_reason = ''
        self._last_result = PASSED
        # Hold reference to the stdout and stderr streams,
        # it has to be done now since super method can change
        # theses for buffering
        self._stdout_backup = sys.stdout
        self._stderr_backup = sys.stderr
        self.stream_buffer = io.StringIO()
        sys.stderr = CatchedStream(sys.stderr, self.stream_buffer)
        sys.stdout = CatchedStream(sys.stdout, self.stream_buffer)
        setattr(self.stream, '_buffer', self.stream_buffer)
        cast(Any, test).extra = []
        cast(Any, test).steps = []

        # Test metadata
        tags = parse_tags(test._testMethodDoc)
        test_id = self._get_test_id(test)

        # Create UUID
        if any(uuid := tags.get('test-id', [])):
            id_tag = uuid[0]
            if '#' in id_tag:
                replaced_placeholder = id_tag.replace('#', str(self._get_ddt_uuid_index(id_tag)))
                tags['test-id'] = [replaced_placeholder]
                uuid = f'{replaced_placeholder}_{self._name}'
            else:
                uuid = f'{id_tag}_{self._name}'
        else:
            uuid = f'{test_id}_{self._name}'

        self._test_metadata = {'uuid': uuid, 'tags': tags, 'test_id': test_id}

        super().startTest(test)

    @override
    def stopTest(self, test: unittest.TestCase):  # noqa: PLR0912, PLR0915
        """
        This method is called after execution of the given test

        :param test: executed test
        """
        testcase_name = test.__class__.__name__
        self.test_execution_time = time.perf_counter() - self.test_start_time
        self.suite_execution_time += self.test_execution_time
        self.total_execution_time += self.test_execution_time
        self.num_tests += 1

        super().stopTest(test)

        self.stream_buffer.seek(0)
        # and restore original streams
        sys.stdout = self._stdout_backup
        sys.stderr = self._stderr_backup

        if self._last_result == PASSED:
            self.results['testcases'][testcase_name]['passed'] += 1
        elif self._last_result == SKIPPED:
            self.results['testcases'][testcase_name]['skipped'] += 1
        elif self._last_result == FAILED:
            self.results['testcases'][testcase_name]['failed'] += 1
        elif self._last_result == ERRORED:
            self.results['testcases'][testcase_name]['errored'] += 1
        elif self._last_result == EXPECTED_FAILURE:
            self.results['testcases'][testcase_name]['expected_failures'] += 1
        elif self._last_result == UNEXPECTED_SUCCESS:
            self.results['testcases'][testcase_name]['unexpected_successes'] += 1

        # over all test case result
        if self.results['testcases'][testcase_name]['errored'] != 0:
            self.results['testcases'][testcase_name]['result'] = ERRORED
        elif self.results['testcases'][testcase_name]['failed'] != 0:
            self.results['testcases'][testcase_name]['result'] = FAILED
        elif self.results['testcases'][testcase_name]['passed'] != 0:
            self.results['testcases'][testcase_name]['result'] = PASSED

        uuid = self._test_metadata['uuid']
        test_id = self._test_metadata['test_id']
        test_tags = self._test_metadata['tags']
        level = self._name
        output = self.stream_buffer.read()
        test_time = self.test_execution_time
        self._process_test_extra(test, test_id)

        # Propagate info that normal assertion overwrites ERRORED subtest
        has_subtest_error = any(st.get('result') == ERRORED for st in self.subtests)
        subtest_error_overwritten = self._last_result == FAILED and has_subtest_error
        flags = [Flag.ROOT_FAILURE_MASKS_SUBTEST_ERROR] if subtest_error_overwritten else []

        self.results['testcases'][testcase_name]['time'] = self.suite_execution_time
        self.results['testcases'][testcase_name]['tests'].append(
            {
                'subtests': self.subtests,
                'skip_reason': self.skip_reason,
                'id': test_id,
                'test_uuid': uuid,
                'name': test._testMethodName,
                'time': test_time,
                'description': parse_description(test._testMethodDoc),
                'steps': parse_steps(cast(Any, test).steps, test._testMethodDoc, uuid),
                'tags': test_tags,
                'result': self._last_result,
                'output': output,
                'errors': self._errors_strings,
                'extra': cast(Any, test).extra,
                'flags': flags,
            }
        )

        self._summary.results += self._last_result

        if level not in self._summary.levels:
            self._summary.levels[level] = {'execution': {}, 'tests': 0}

        self._summary.levels[level]['tests'] += 1

        if 'execution' in test_tags:
            for execution in test_tags['execution']:
                if execution not in self._summary.execution:
                    self._summary.execution[execution] = 0

                if execution not in self._summary.levels[level]['execution']:
                    self._summary.levels[level]['execution'][execution] = 0

                self._summary.execution[execution] += 1
                self._summary.levels[level]['execution'][execution] += 1

        self._record(
            testcase_name=testcase_name,
            test_id=test_id,
            uuid=uuid,
            test_steps=cast(Any, test).steps,
            description=test._testMethodDoc,
            result=self._last_result,
            comment=self.skip_reason,
            subtests=self.subtests,
            duration=test_time,
            output=output,
            error_strings=self._errors_strings,
            extra=cast(Any, test).extra,
            flags=flags,
        )

    @override
    def addSuccess(self, test: unittest.TestCase):
        """
        This method is called after successfull end of the test method.

        :param test: successful test
        """
        super().addSuccess(test)

    @override
    def addError(self, test: unittest.TestCase, err):
        """
        This method is called when error occurs.

        :param test: errored test
        :param err: test error
        """
        super().addError(test, err)

        try:
            if err is not None:
                for ex in err[1].args:
                    img = self._render_img(ex)

                    if img is not None:
                        cast(Any, test).extra.append(ex)

            test_id = self._test_metadata['test_id']
            self._process_test_extra(test, test_id)

            self._issues['errors'].append(
                {
                    'test': test_id,
                    'test_uuid': self._test_metadata['uuid'],
                    'sub-test': None,
                    'result': ERRORED,
                    'message': self._format_exc_info(err, test),
                    'extra': cast(Any, test).extra,
                    'bug-id': '',
                    'comment': '',
                    'justified': '',
                    'tags': self._test_metadata['tags'],
                }
            )
        except AttributeError:
            pass
        finally:
            self._errors_strings.append(self._format_exc_info(err, test))
            self._last_result = ERRORED

    @override
    def addFailure(self, test: unittest.TestCase, err):
        """
        This method is called upon assertion failure.

        :param test: failed test
        :param err: test error
        """
        super().addFailure(test, err)

        if err is not None:
            for ex in err[1].args:
                cast(Any, test).extra.append(ex)

        test_id = self._test_metadata['test_id']
        self._process_test_extra(test, test_id)

        self._issues['failures'].append(
            {
                'test': test_id,
                'test_uuid': self._test_metadata['uuid'],
                'sub-test': None,
                'result': FAILED,
                'message': self._format_exc_info(err, test),
                'extra': cast(Any, test).extra,
                'bug-id': '',
                'comment': '',
                'justified': '',
                'tags': self._test_metadata['tags'],
            }
        )
        self._errors_strings.append(self._format_exc_info(err, test))
        self._last_result = FAILED

    @override
    def addSubTest(self, test: unittest.TestCase, subtest: unittest.TestCase, err):
        """
        This method is called after sub-test is done.

        :param test: test
        :param subtest: tests subtest
        :param err: test error
        """
        if not hasattr(subtest, 'extra'):
            cast(Any, subtest).extra = []

        if err is not None:
            cast(Any, subtest).extra += list(err[1].args)

        test_id = self._test_metadata['test_id']
        test_uuid = self._test_metadata['uuid']
        subtest_id, subtest_uuid = self._get_subtest_ids(subtest)
        self._process_test_extra(subtest, subtest_id)
        num = 1 + len(self.subtests)
        params = self._clean_params(dict(cast(Any, subtest).params))

        self.subtests.append(
            {
                'num': num,
                'subtest_id': subtest_id,
                'subtest_uuid': subtest_uuid,
                'name': str(params),
                'result': PASSED,
                'extra': cast(Any, subtest).extra,
                'parameters': params,
            }
        )

        # `err` contains info about errors and failures, if `None`, sub-test passed
        if err is not None:
            err_str = self._format_exc_info(err, test)
            self.subtests[-1]['error'] = err_str
            # Append error to list of errors, first line is the subtest name with black background.
            self._errors_strings.append(f'{colorama.Back.BLACK}{subtest}{colorama.Back.RESET}\n{err_str}')

            # Subtest errored if the exception is not a failure or derived exception
            if not issubclass(err[0], test.failureException):
                subtest_result = ERRORED
                self.subtests[-1]['result'] = subtest_result
                self._last_result = ERRORED
            else:
                subtest_result = FAILED
                self.subtests[-1]['result'] = subtest_result
                # We want to keep overall test result ERRORED if already set, ERRORED means that test is not working.
                if self._last_result != ERRORED:
                    self._last_result = FAILED

            issue = {
                'test': test_id,
                'test_uuid': test_uuid,
                'subtest_uuid': subtest_uuid,
                'sub-test': subtest_id,
                'num': num,
                'message': err_str,
                'extra': cast(Any, subtest).extra,
                'result': subtest_result,
                'bug-id': '',
                'comment': '',
                'justified': '',
                'tags': self._test_metadata['tags'],
            }

            self._issues['errors' if subtest_result == ERRORED else 'failures'].append(issue)

        super().addSubTest(test, subtest, err)

    @override
    def addSkip(self, test: unittest.TestCase, reason: str):
        """
        This method is called after skip of the test.

        :param test: skipped test
        :param reason: reason of test skip
        """
        super().addSkip(test, reason)
        # When sub test is skipped, this method is called as well, so only way how to
        # detect skipped sub tests is to check the test class.
        if test.__class__.__name__ == '_SubTest':
            subtest_id, subtest_uuid = self._get_subtest_ids(test)
            params = self._clean_params(dict(cast(Any, test).params))
            self.subtests.append(
                {
                    'num': 1 + len(self.subtests),
                    'subtest_id': subtest_id,
                    'subtest_uuid': subtest_uuid,
                    'name': str(params),
                    'result': SKIPPED,
                    'reason': reason,
                    'parameters': params,
                }
            )
        else:
            self.skip_reason = reason
            self._last_result = SKIPPED

    @override
    def addExpectedFailure(self, test: unittest.TestCase, err):
        """
        This method is called when test marked with @expectedFailure decorator fails.

        :param test: expected failure test
        :param err: test error
        """
        super().addExpectedFailure(test, err)

        test_id = self._test_metadata['test_id']

        self._issues['expected_failures'].append(
            {
                'test': test_id,
                'test_uuid': self._test_metadata['uuid'],
                'sub-test': None,
                'result': EXPECTED_FAILURE,
                'message': self._format_exc_info(err, test),
                'extra': cast(Any, test).extra,
                'bug-id': '',
                'comment': self._extract_assertion_comment(err),
                'justified': '',
                'tags': self._test_metadata['tags'],
            }
        )
        self._errors_strings.append(self._format_exc_info(err, test))
        self._last_result = EXPECTED_FAILURE

    @override
    def addUnexpectedSuccess(self, test: unittest.TestCase):
        """
        This method is called when test marked with @expectedFailure decorator succeeds.

        :param test: unexpectly succeeded test
        """
        super().addUnexpectedSuccess(test)

        test_id = self._test_metadata['test_id']

        self._issues['unexpected_successes'].append(
            {
                'test': test_id,
                'test_uuid': self._test_metadata['uuid'],
                'sub-test': None,
                'result': UNEXPECTED_SUCCESS,
                'message': 'Test is expected to fail, but it unexpectedly succeeded.',
                'extra': cast(Any, test).extra,
                'bug-id': '',
                'comment': '',
                'justified': '',
                'tags': self._test_metadata['tags'],
            }
        )

        self._last_result = UNEXPECTED_SUCCESS

    def _extract_assertion_comment(self, err) -> str:
        """
        Extract user comment from an exception raised in an `@expectedFailure` test.

        :param err: exception info tuple ``(type, value, traceback)`` as passed by unittest
        :return: user message, or the whole exception text if there is no separator
        """
        if not err or len(err) < 2 or err[1] is None:  # noqa: PLR2004
            return ''

        exc_value = err[1]
        err_str = str(exc_value).strip()

        if ' : ' in err_str:
            return err_str.split(' : ', 1)[1].strip()

        # Fallback for native Python assert: assert a == b, "comment"
        return err_str

    def _record(  # noqa: PLR0913
        self,
        *,
        testcase_name: str,
        test_id: str,
        uuid: str,
        test_steps: list[dict[str, Any]],
        description: str,
        result: Result,
        comment='',
        subtests: list[dict[str, Any]] = [],
        duration: float = 0.0,
        output: str = '',
        error_strings: list[str] = [],
        extra: Any = None,
        flags: list[Flag] = [],
    ):
        """
        Adds executed test to the trace record

        :param testcase_name: name of the test case class
        :param test_id: id of the test
        :param test_steps: steps of the test
        :param description: test docstring
        :param result: result of the test execution
        :param comment: test comment
        :param subtests: all subtests of this test
        :param duration: execution time of the test
        :param output: terminal string output
        :param error_strings: list of terminal error strings
        :param extra: extra test result data (text, image reference)
        """
        requirements = parse_requirements(description)
        steps = parse_steps(test_steps, description, uuid)
        description = parse_description(description)

        self._requirements.update(requirements)
        self._tests.append(
            {
                'case': testcase_name,
                'result': result,
                'tags': self._test_metadata['tags'],
                'description': description,
                'steps': steps,
                'requirements': requirements,
                'test_id': test_id,
                'test_uuid': uuid,
                'comment': comment,
                'level': self._name,
                'subtests': deepcopy(subtests),
                'duration': duration,
                'output': output,
                'errors': error_strings,
                'extra': extra,
                'flags': flags,
            }
        )

    @staticmethod
    def _clean_params(params: dict) -> dict:
        """
        Make subtest parameters serializable and readable: enum members become `EnumClass.MEMBER`.

        :param params: subtest parameters
        :return: copy of the parameters with enum members replaced by their names
        """
        return {k: f'{type(v).__name__}.{v.name}' if isinstance(v, enum.Enum) else v for k, v in params.items()}

    def _format_exc_info(self, err, test: unittest.TestCase) -> str:
        exc_func = getattr(self, '_exc_info_to_string', None)
        if callable(exc_func):
            return exc_func(err, test)
        return str(err[1] if err else '')

    def _write_file(self, filename: str, content: str):
        """
        Writes content to the given filename

        :param filename: name of the file
        :param content: content of the file
        """
        dir_name = os.path.dirname(os.path.abspath(filename))

        if not os.path.exists(dir_name):
            os.makedirs(dir_name)

        with open(filename, 'w', encoding='utf-8') as f:
            f.write(content)

        print(f'... created output {filename}')

    def _serialize(self, content, filename: str):
        """
        Serializes given content into yaml/json file

        :param content: content to be serialized
        :param filename: name of new serialized file
        """
        if filename.lower().endswith(('yaml', 'yml')):
            serialized = yaml.dump(content, Dumper=SafeReportDumper)
        elif filename.lower().endswith('json'):
            serialized = json.dumps(content, default=str, sort_keys=True, indent=4)
        else:
            raise ValueError(f'Invalid filename {filename}, only JSON and YAML files are supported.')

        self._write_file(filename, serialized)

    def _issues_relative_to(self, base_path: str) -> dict[str, Any]:
        """
        Modifies paths in the issues to be relative to the given filename

        :param base_path: new path to be used as a base path
        :return: updated issues
        """
        issues = deepcopy(self._issues)

        for issue in issues['errors'] + issues['failures']:
            for extra in issue['extra']:
                if extra['type'] == 'image-reference':
                    extra['value'] = rel_path(base_path, extra['value'])

        return issues

    def serialize_issues(self, filename: str):
        """
        Serializes test result into yaml/json file

        :param filename: filename to put the serialized form into
        """
        self._issues['run'] = {
            'user-data': self._user_data,
            'date-time': self.run_start_timestamp,
            'level': self._name,
            'dut': self._dut,
            'brunhilda-version': brunhilda_version,
            'execution-id': self._execution_id,
        }

        issues = self._issues_relative_to(filename)
        self._serialize(issues, filename)

    def serialize_tests(self, filename: str):
        """
        Serializes executed tests

        :param filename: filename to put the serialized form into
        """
        test_cases = []

        for test_case in self.results['testcases'].values():
            test_cases.append(
                {
                    'name': test_case['name'],
                    'description': test_case['description'],
                    'time': test_case['time'],
                    'id': test_case['id'],
                }
            )

        tests_output = {
            'tests': self._tests,
            'run': {
                'user-data': self._user_data,
                'date-time': self.run_start_timestamp,
                'level': self._name,
                'dut': self._dut,
                'env-info': self._env_info,
                'brunhilda-version': brunhilda_version,
                'execution-id': self._execution_id,
            },
            'test-cases': test_cases,
        }

        self._serialize(tests_output, filename)

    def print(self, output_formater: Any, filename: str):
        """
        Prints test results with the given result output.

        :param output_formater: output formater
        :param filename: name of the new file
        """
        if filename is not None:
            output_formater.path = filename
            output = output_formater.print(self._env_info, self._user_data, self.results, self._summary)
            self._write_file(filename, output)
