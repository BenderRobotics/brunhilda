from __future__ import annotations

import re
import warnings
from typing import Any


class StepFormattingWarning(UserWarning):
    """Warning issued when a test step line has invalid or suspicious indentation."""


def parse_tags(description: str) -> dict[str, list[str] | str]:
    """
    Extracts tags from the test description.

    :param description: test description (docstring)
    :return: dictionary of tags, key is the tag name, value is the tag value
    """
    excluded_tags = ('steps', 'endsteps')
    tags = {}

    if description and isinstance(description, str):
        for line in description.splitlines():
            line_stripped = line.strip()

            if line_stripped.startswith('@'):
                pair = line_stripped.split(' ')
                tag = pair[0]
                tag = tag.strip('@').strip(':').lower()

                if tag not in excluded_tags:
                    if len(pair) > 1:
                        value = ' '.join(pair[1:])
                        value = value.split(',')
                    else:
                        value = ['']

                    tags[tag] = [v.strip('; ') for v in value]  # strip ; and space

    return tags


def parse_requirements(description: str) -> list[str]:
    """
    Extracts requirements from the test description.

    :param description: test description (docstring)
    :return: list of test requirements
    """
    specs = None

    if description and isinstance(description, str):
        for line in description.splitlines():
            specs = re.search(r'@spec[:\s]\s*\w.+', line.strip())

            if specs:
                break

    if specs is not None:
        specs = re.sub(r'@spec[:\s]s*', '', specs.group(0))
        specs = [' '.join(spec.split()) for spec in specs.split(',')]
    else:
        specs = ['-']

    return specs


def parse_steps(test_steps: list[dict[str, Any]], description: str, test_id: str = 'unknown') -> list[dict[str, Any]]:  # noqa: PLR0912, PLR0915
    """
    Extracts test description without tags from the docstring.

    :param test_steps: list of executed steps
    :param description: test description (docstring)
    :param test_id: test ID used for possible error message
    :return: list of parsed test steps enriched with execution results.
    """
    steps = []
    steps_active = False
    step_description_active = False
    step = None

    reg_step_description = re.compile(r'^\s*(?P<num>\d+)\)\s*>\s*')
    reg_step_expectation = re.compile(r'^\s*>\s*')
    expected_indent = 0

    if description and isinstance(description, str):
        for line in description.splitlines():
            stripped = line.strip()

            if stripped.startswith('@steps'):
                steps_active = True
            elif stripped.startswith('@endsteps'):
                steps_active = False
            elif steps_active:
                # check if line stars with "1) >" (or other number)
                if match_desc := reg_step_description.match(line):
                    if step:
                        steps.append(step)

                    step = {
                        'number': int(match_desc.group('num')),
                        'description': '',
                        'expectation': '',
                        'result': '',
                        'comment': '',
                        'obtained': '',
                    }
                    dynamic_spaces = ' ' * len(match_desc.group(0))
                    step['description'] = reg_step_description.sub(dynamic_spaces, line)
                    step_description_active = True
                    expected_indent = len(match_desc.group(0))

                # this will happen only for invalid input, but cover the option to prevent errors
                elif step is None:
                    continue

                # check if line stars with "  >"
                elif match_exp := reg_step_expectation.match(line):
                    step_description_active = False
                    dynamic_spaces = ' ' * len(match_exp.group(0))
                    step['expectation'] = reg_step_expectation.sub(dynamic_spaces, line)
                    expected_indent = len(match_exp.group(0))

                # if still in description, append to description
                elif step_description_active:
                    if stripped:  # Ignore empty rows
                        _check_step_indent(line, expected_indent, test_id, step['number'], 'description')
                    step['description'] = str(step['description']) + '\n' + line

                # otherwise append to expectation
                elif step:
                    if stripped:  # Ignore empty rows
                        _check_step_indent(line, expected_indent, test_id, step['number'], 'expectation')
                    step['expectation'] = str(step['expectation']) + '\n' + line
    if step:
        steps.append(step)

    for test_step in test_steps:
        for i in range(len(steps)):
            if steps[i]['number'] == test_step['number']:
                steps[i]['result'] = test_step['result']
                steps[i]['comment'] = test_step['comment']
                steps[i]['obtained'] = test_step['obtained']

    return steps


def parse_description(description: str | None) -> str:
    """
    Extracts test description without tags from the docstring.

    :param description: test description (docstring)
    :return: description text stripped of tags and step blocks
    """
    if not description:
        return ''

    lines = []
    block_active = False

    if description and isinstance(description, str):
        for line in description.splitlines():
            if not line.strip().startswith('@') and not block_active:
                lines.append(line)

            if line.strip().startswith('@steps'):
                block_active = True
            elif line.strip().startswith('@endsteps'):
                block_active = False

    return '\n'.join(lines)


def _check_step_indent(line, expected_indent, test_id, step_number, part) -> None:
    """
    Warn if a step continuation line starts left of the step text column.

    :param line: docstring line to check
    :param expected_indent: column where the step text (after `N) >` or `>`) starts
    :param test_id: test ID shown in the warning
    :param step_number: step number shown in the warning
    :param part: `'description'` or `'expectation'`, shown in the warning
    """
    line_indent = len(line) - len(line.lstrip())
    if line_indent < expected_indent:
        warnings.warn(
            f'Badly formatted step in test "{test_id}", step {step_number} ({part}): '
            f'line starts at column {line_indent}, but expected column >= {expected_indent}. '
            f'Line content: {line.strip()!r}',
            category=StepFormattingWarning,
        )
