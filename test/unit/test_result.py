import enum
import io
import sys
import unittest
from unittest.mock import MagicMock, patch

import pytest
import yaml

import brunhilda.result as target_module
from brunhilda.result import BRunhildaTestResult, CatchedStream, SafeReportDumper, yaml_str_presenter


@pytest.fixture
def mock_dependencies(mocker):
    # Mock Summary class
    mock_summary = MagicMock()
    mock_summary.result = 'PASSED'
    mock_summary.results = ''
    mocker.patch.object(target_module, 'Summary', return_value=mock_summary)

    # Functions mock parser
    mocker.patch.object(target_module, 'parse_description', return_value='Parsed Desc')
    mocker.patch.object(target_module, 'parse_requirements', return_value={'REQ-1'})
    mocker.patch.object(target_module, 'parse_steps', return_value=[])
    mocker.patch.object(target_module, 'parse_tags', return_value={'tag': 'val'})
    mocker.patch.object(target_module, 'rel_path', side_effect=lambda b, t: f'rel/{t}')


@pytest.fixture
def result_instance(mock_dependencies):
    stream = io.StringIO()
    BRunhildaTestResult._renderers = None
    runner = BRunhildaTestResult(
        stream=stream, descriptions=True, verbosity=1, name='TestRun', dut='Device1', extra_data_path='/tmp/extra'
    )
    return runner


@pytest.fixture
def dummy_test_case():

    class DummyTest(unittest.TestCase):
        def test_dummy(self):
            """Dummy docstring"""
            pass

    return DummyTest('test_dummy')


# --- Tests yaml_str_presenter ---


def test_yaml_str_presenter():
    dumper = MagicMock()

    yaml_str_presenter(dumper, 'hello')
    dumper.represent_scalar.assert_called_with('tag:yaml.org,2002:str', 'hello')

    yaml_str_presenter(dumper, 'line1\nline2')
    dumper.represent_scalar.assert_called_with('tag:yaml.org,2002:str', 'line1\nline2', style='|')


# --- Test CatchedStream ---


class TestCatchedStream:
    def test_write_dual(self):
        stream = io.StringIO()
        buffer = io.StringIO()
        catched = CatchedStream(stream, buffer)

        catched.write('test')

        assert stream.getvalue() == 'test'
        assert buffer.getvalue() == 'test'

    def test_writeln_dual(self):
        stream = io.StringIO()
        buffer = io.StringIO()
        catched = CatchedStream(stream, buffer)

        catched.writeln('line')

        expected = 'line\n'
        assert stream.getvalue() == expected
        assert buffer.getvalue() == expected

    def test_writeln_empty(self):
        stream = io.StringIO()
        buffer = io.StringIO()
        catched = CatchedStream(stream, buffer)

        catched.writeln()
        assert stream.getvalue() == ''
        assert buffer.getvalue() == '\n'

    def test_getattr(self):
        stream = io.StringIO()
        buffer = io.StringIO()
        catched = CatchedStream(stream, buffer)

        catched.write('abc')
        assert catched.getvalue() == 'abc'

    @pytest.mark.skipif(
        sys.version_info >= (3, 11),
        reason="Since Python 3.11 the object class has own __getstate__ and AttributeError isn't raised.",
    )
    def test_getattr_forbidden(self):
        stream = io.StringIO()
        buffer = io.StringIO()
        catched = CatchedStream(stream, buffer)

        with pytest.raises(AttributeError):
            _ = catched.__getstate__


# --- Tests BRunhildaTestResult ---


class TestBRunhildaTestResult:
    def test_init(self, result_instance):
        assert result_instance.name == 'TestRun'
        assert result_instance.dut == 'Device1'
        assert result_instance.stream_buffer is not None
        assert isinstance(result_instance.stream, CatchedStream)

    def test_start_stop_test(self, result_instance, dummy_test_case):
        with patch('sys.stdout', new=io.StringIO()):
            result_instance.startTest(dummy_test_case)
            assert isinstance(sys.stdout, CatchedStream)
            assert hasattr(dummy_test_case, 'extra')
            assert hasattr(dummy_test_case, 'steps')

            result_instance.stopTest(dummy_test_case)
            assert sys.stdout is not isinstance(sys.stdout, CatchedStream)

            case_name = 'DummyTest'
            assert len(result_instance.results['testcases'][case_name]['tests']) == 1
            assert result_instance.num_tests == 1

    def test_add_success(self, result_instance, dummy_test_case):
        result_instance.startTest(dummy_test_case)
        result_instance.addSuccess(dummy_test_case)
        result_instance.stopTest(dummy_test_case)

        stats = result_instance.results['testcases']['DummyTest']
        assert stats['passed'] == 1
        assert stats['result'] == 'PASSED'

    def test_add_failure_with_exception(self, result_instance, dummy_test_case):
        result_instance.startTest(dummy_test_case)

        try:
            raise AssertionError('Error')
        except AssertionError:
            err = sys.exc_info()
            result_instance.addFailure(dummy_test_case, err)

        result_instance.stopTest(dummy_test_case)

        stats = result_instance.results['testcases']['DummyTest']
        assert stats['failed'] == 1
        assert stats['result'] == 'FAILED'

        assert len(result_instance._issues['failures']) == 1
        assert 'AssertionError' in result_instance._issues['failures'][0]['message']

    def test_add_error_with_image(self, result_instance, dummy_test_case, mocker):
        result_instance.startTest(dummy_test_case)

        # Mock _render_img to return fake image for any arg
        mocker.patch.object(result_instance, '_render_img', return_value=(b'fake_img', 'image/png'))

        try:
            # Simulate exception which holds image in args
            raise RuntimeError('ImageError')
        except RuntimeError:
            err = sys.exc_info()
            result_instance.addError(dummy_test_case, err)

        assert len(dummy_test_case.extra) > 0
        assert dummy_test_case.extra[0]['value'] == 'ImageError'

        result_instance.stopTest(dummy_test_case)
        stats = result_instance.results['testcases']['DummyTest']
        assert stats['errored'] == 1

    def test_add_subtest(self, result_instance, dummy_test_case):
        result_instance.startTest(dummy_test_case)

        subtest = unittest.TestCase()
        subtest.id = lambda: 'dummy_module.test_dummy (param = 1)'
        subtest.params = {'param': 1}
        subtest._testMethodName = 'test_dummy'

        result_instance.addSubTest(dummy_test_case, subtest, None)
        assert len(result_instance.subtests) == 1
        assert result_instance.subtests[0]['result'] == 'PASSED'

        try:
            raise AssertionError('SubFail')
        except AssertionError:
            err = sys.exc_info()
            result_instance.addSubTest(dummy_test_case, subtest, err)

        assert len(result_instance.subtests) == 2
        assert result_instance.subtests[1]['result'] == 'FAILED'
        assert result_instance._last_result == 'FAILED'

        result_instance.stopTest(dummy_test_case)

    def test_add_skip(self, result_instance, dummy_test_case):
        result_instance.startTest(dummy_test_case)
        result_instance.addSkip(dummy_test_case, 'Reason')
        result_instance.stopTest(dummy_test_case)

        stats = result_instance.results['testcases']['DummyTest']
        assert stats['skipped'] == 1
        assert result_instance.skip_reason == 'Reason'

    def test_render_img_pil(self, result_instance):
        # Mock PIL Image object
        mock_pil_image = MagicMock()
        mock_pil_image.size = (100, 100)
        mock_pil_image.save = MagicMock()

        with patch('io.BytesIO') as mock_io:
            mock_io.return_value.getvalue.return_value = b'encoded_bytes'

            res = result_instance._render_img(mock_pil_image)

            assert res is not None
            assert res[0] == b'encoded_bytes'
            assert res[1] == 'image/jpeg'

    def test_store_img(self, result_instance, mocker):
        # Mock os.makedirs and os.path.exists
        mocker.patch('os.makedirs')
        mocker.patch('os.path.exists', return_value=False)
        mocker.patch('os.path.isfile', return_value=False)

        # Mock PIL.Image.open
        mock_pil_open = mocker.patch('PIL.Image.open')
        mock_img_obj = MagicMock()
        mock_pil_open.return_value = mock_img_obj

        img_bytes = b'fake_bytes'
        path = result_instance._store_img('screenshot.png', img_bytes)

        assert '/tmp/extra' in path
        assert path.endswith('.jpg')
        mock_img_obj.save.assert_called_once()

    def test_serialize_methods(self, result_instance, mocker):
        mock_write = mocker.patch.object(result_instance, '_write_file')

        data = {'key': 'value'}

        # JSON
        result_instance._serialize(data, 'output.json')
        mock_write.assert_called()
        args, _ = mock_write.call_args
        assert args[0] == 'output.json'
        assert '"key": "value"' in args[1]

        # YAML
        result_instance._serialize(data, 'output.yaml')
        mock_write.assert_called()

    def test_subtest_enum_yaml_serialization(self, result_instance):
        class Connectors(enum.Enum):
            X1 = 'x1'

        class Numbers(enum.IntEnum):
            ONE = 1

        class SubTestSample(unittest.TestCase):
            def test_passed_enums(self):
                with self.subTest(p=Connectors.X1):
                    pass
                with self.subTest(n=Numbers.ONE):
                    pass

            def test_skipped_enum(self):
                with self.subTest(s=Connectors.X1):
                    self.skipTest('skipped connector')

        SubTestSample('test_passed_enums').run(result_instance)

        # Serialize subtests to YAML and ensure yaml.safe_load can load them back
        yaml_content = yaml.dump(result_instance.subtests, Dumper=SafeReportDumper)
        loaded = yaml.safe_load(yaml_content)

        assert len(loaded) == 2

        assert loaded[0]['name'] == "{'p': 'Connectors.X1'}"
        assert loaded[0]['parameters'] == {'p': 'Connectors.X1'}
        assert loaded[0]['result'] == 'PASSED'

        assert loaded[1]['name'] == "{'n': 'Numbers.ONE'}"
        assert loaded[1]['parameters'] == {'n': 'Numbers.ONE'}
        assert loaded[1]['result'] == 'PASSED'

        SubTestSample('test_skipped_enum').run(result_instance)

        # Serialize subtests to YAML and ensure yaml.safe_load can load them back
        yaml_content = yaml.dump(result_instance.subtests, Dumper=SafeReportDumper)
        loaded = yaml.safe_load(yaml_content)

        assert len(loaded) == 1

        assert loaded[0]['name'] == "{'s': 'Connectors.X1'}"
        assert loaded[0]['parameters'] == {'s': 'Connectors.X1'}
        assert loaded[0]['result'] == 'SKIPPED'
        assert loaded[0]['reason'] == 'skipped connector'

        # Roundtrip check via result_instance._serialize
        written = {}
        result_instance._write_file = lambda filename, content: written.update({filename: content})
        result_instance._serialize(result_instance.subtests, 'tests.yaml')
        assert yaml.safe_load(written['tests.yaml']) == loaded

    def test_uuid_default_without_test_id_tag(self, result_instance, dummy_test_case, mocker):
        mocker.patch.object(target_module, 'parse_tags', return_value={'tag': 'val'})

        result_instance.startTest(dummy_test_case)

        expected_test_id = result_instance._get_test_id(dummy_test_case)
        expected_uuid = f'{expected_test_id}_TestRun'

        assert result_instance._test_metadata['uuid'] == expected_uuid

        result_instance.stopTest(dummy_test_case)

        test_record = result_instance.results['testcases']['DummyTest']['tests'][0]
        assert test_record['test_uuid'] == expected_uuid

    def test_uuid_with_static_test_id_tag(self, result_instance, dummy_test_case, mocker):
        mocker.patch.object(target_module, 'parse_tags', return_value={'test-id': ['TC-100']})

        result_instance.startTest(dummy_test_case)

        expected_uuid = 'TC-100_TestRun'
        assert result_instance._test_metadata['uuid'] == expected_uuid
        assert result_instance._test_metadata['tags']['test-id'] == ['TC-100']

        result_instance.stopTest(dummy_test_case)

        test_record = result_instance.results['testcases']['DummyTest']['tests'][0]
        assert test_record['test_uuid'] == expected_uuid

    def test_uuid_with_empty_test_id_tag(self, result_instance, dummy_test_case, mocker):
        mocker.patch.object(target_module, 'parse_tags', return_value={'test-id': ['']})

        result_instance.startTest(dummy_test_case)

        expected_uuid = 'DummyTest.test_dummy_TestRun'
        assert result_instance._test_metadata['uuid'].endswith(expected_uuid)
        assert result_instance._test_metadata['tags']['test-id'] == ['']

        result_instance.stopTest(dummy_test_case)

        test_record = result_instance.results['testcases']['DummyTest']['tests'][0]
        assert test_record['test_uuid'].endswith(expected_uuid)

    def test_uuid_with_ddt_placeholder(self, result_instance, dummy_test_case, mocker):
        mocker.patch.object(target_module, 'parse_tags', return_value={'test-id': ['DDT-#']})
        result_instance.startTest(dummy_test_case)
        assert result_instance._test_metadata['tags']['test-id'] == ['DDT-1']
        result_instance.stopTest(dummy_test_case)

        mocker.patch.object(target_module, 'parse_tags', return_value={'test-id': ['DDT-#']})
        result_instance.startTest(dummy_test_case)
        assert result_instance._test_metadata['tags']['test-id'] == ['DDT-2']
        result_instance.stopTest(dummy_test_case)

        mocker.patch.object(target_module, 'parse_tags', return_value={'test-id': ['OTHER-#']})
        result_instance.startTest(dummy_test_case)
        assert result_instance._test_metadata['tags']['test-id'] == ['OTHER-1']
        result_instance.stopTest(dummy_test_case)

    @pytest.mark.parametrize(
        ('exc', 'expected_comment'),
        [
            (AssertionError('1 != 2 : message'), 'message'),
            (AssertionError('False is not true : the condition does not apply'), 'the condition does not apply'),
            (AssertionError('native assert failed'), 'native assert failed'),
            (AssertionError("'aaa' != 'bbb'\n- aaa\n+ bbb\n : diff in text"), 'diff in text'),
            (AssertionError(''), ''),
            (
                AssertionError("'AA : BB' != 'BB : AA' : this is some message : containing colon"),
                "BB' != 'BB : AA' : this is some message : containing colon",
            ),
        ],
    )
    def test_extract_assertion_comment(self, result_instance, exc, expected_comment):
        """Verify extraction of clean message from various AssertionError formats."""
        err = (type(exc), exc, None)
        assert result_instance._extract_assertion_comment(err) == expected_comment

    @pytest.mark.parametrize(
        'invalid_err',
        [
            None,
            (),
            (AssertionError, None, None),
        ],
    )
    def test_extract_assertion_comment_edge_cases(self, result_instance, invalid_err):
        """Verify resistance to empty and invalid err inputs."""
        assert result_instance._extract_assertion_comment(invalid_err) == ''

    def test_add_expected_failure_with_comment(self, result_instance, dummy_test_case):
        """Verify saving of extracted message."""
        result_instance.startTest(dummy_test_case)

        expected_msg = 'message'
        try:
            dummy_test_case.assertEqual(1, 2, expected_msg)  # noqa: PT009
        except AssertionError:
            err = sys.exc_info()
            result_instance.addExpectedFailure(dummy_test_case, err)

        result_instance.stopTest(dummy_test_case)

        assert len(result_instance._issues['expected_failures']) == 1
        issue = result_instance._issues['expected_failures'][0]

        assert issue['comment'] == expected_msg
        assert issue['test'] == result_instance._test_metadata['test_id']
        assert 'AssertionError' in issue['message']
        assert result_instance._last_result == target_module.EXPECTED_FAILURE

    def test_add_unexpected_success(self, result_instance, dummy_test_case):
        """Verify adding unexpected success and populating the issue record."""
        result_instance.startTest(dummy_test_case)
        result_instance.addUnexpectedSuccess(dummy_test_case)
        result_instance.stopTest(dummy_test_case)

        assert len(result_instance._issues['unexpected_successes']) == 1
        issue = result_instance._issues['unexpected_successes'][0]

        assert issue['test'] == result_instance._test_metadata['test_id']
        assert issue['test_uuid'] == result_instance._test_metadata['uuid']
        assert issue['sub-test'] is None
        assert issue['result'] == target_module.UNEXPECTED_SUCCESS
        assert issue['message'] == 'Test is expected to fail, but it unexpectedly succeeded.'
        assert issue['extra'] == dummy_test_case.extra
        assert issue['tags'] == result_instance._test_metadata['tags']
        assert issue['comment'] == ''
        assert issue['bug-id'] == ''
        assert issue['justified'] == ''

        assert result_instance._last_result == target_module.UNEXPECTED_SUCCESS
        stats = result_instance.results['testcases']['DummyTest']
        assert stats['unexpected_successes'] == 1
