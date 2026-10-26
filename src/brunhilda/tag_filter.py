from __future__ import annotations

import operator
import re
from typing import Callable, Mapping, Sequence


def _num_compare(tag_values: Sequence[str], expression: str, operator: Callable) -> bool:
    try:
        lh = eval_time(tag_values[0])
        rh = eval_time(expression)
        condition = operator(lh, rh)
        return condition and (len(tag_values) == 1)
    except (ValueError, IndexError):
        return False


def eval_time(expression: str) -> float:
    """
    Parses given time expresion into float value in seconds

    Supported symbols are:
    - s, sec, second, seconds
    - m, min, minute, minutes
    - h, hour, hours
    - d, day, days

    Examples:
    - 1h 1m 1s -> 3661
    - 2 hours 2 minutes 2 seconds -> 7322

    :param expression: expression to be parsed
    :return: seconds
    """
    expression = expression.lower().replace(' ', '')
    times = {
        r'(d(ays?)?)': '*24*60*60+',
        r'(h(ours?)?)': '*60*60+',
        r'(m(in(utes?)?)?)': '*60+',
        r'(s(ec(onds?)?)?)': '+',
    }

    if not expression:
        raise ValueError('Empty string can not be parsed to time value.')

    for pattern, value in times.items():
        match = re.match(r'.*\d+\.?\d*' + pattern + r'.*', expression, re.IGNORECASE)

        if match:
            expression = expression.replace(match.group(1), value)

    chunks = [c for c in expression.split('+') if c]
    sum_ = 0

    for chunk in chunks:
        value = 1.0

        for v in chunk.split('*'):
            if v:
                value *= float(v)

        sum_ += value

    return sum_


def equal(tag_values: Sequence[str], value: str) -> bool:
    return (len(tag_values) == 1) and (value == tag_values[0])


def not_equal(tag_values: Sequence[str], value: str) -> bool:
    return (len(tag_values) == 1) and (value != tag_values[0])


def contains(tag_values: Sequence[str], value: str) -> bool:
    return value in tag_values


def not_contains(tag_values: Sequence[str], value: str) -> bool:
    return value not in tag_values


def gt(tag_values: Sequence[str], value: str) -> bool:
    return _num_compare(tag_values, value, operator.gt)


def ge(tag_values: Sequence[str], value: str) -> bool:
    return _num_compare(tag_values, value, operator.ge)


def lt(tag_values: Sequence[str], value: str) -> bool:
    return _num_compare(tag_values, value, operator.lt)


def le(tag_values: Sequence[str], value: str) -> bool:
    return _num_compare(tag_values, value, operator.le)


def _split_top_level(text: str, delimiter: str) -> list[str]:
    """
    Split string by separators (eg. '&&' or '||'), but only outside of parentheses.
    Also check parentheses pair.

    :param text: filter expression string
    :param delimiter: separator to be used for split
    :return: parts of the condition at the top nesting level
    :raises ValueError: if the parentheses in text are not balanced
    """
    parts = []
    depth = 0
    current: list[str] = []
    i = 0
    n = len(text)
    delim_len = len(delimiter)

    while i < n:
        char = text[i]
        if char == '(':
            depth += 1
            current.append(char)
            i += 1
        elif char == ')':
            depth -= 1
            if depth < 0:
                raise ValueError(f'Unmatched closing parenthesis in "{text}".')
            current.append(char)
            i += 1
        elif depth == 0 and text[i : i + delim_len] == delimiter:
            parts.append(''.join(current))
            current = []
            i += delim_len
        else:
            current.append(char)
            i += 1

    if depth != 0:
        raise ValueError(f'Unmatched opening parenthesis in "{text}".')

    parts.append(''.join(current))
    return parts


def _strip_outer_parentheses(text: str) -> str:
    """
    Removes outer wrapping parentheses only if they wrap the entire expression.
    E.g. '(A || B)' -> 'A || B', but '(A) && (B)' remains unchanged.

    :param text: string to be modified
    :return: parentheses stripped input string
    """
    text = text.strip()
    while text.startswith('(') and text.endswith(')'):
        depth = 0
        matched_at_end = False
        for i, char in enumerate(text):
            if char == '(':
                depth += 1
            elif char == ')':
                depth -= 1
                if depth == 0:
                    matched_at_end = i == (len(text) - 1)
                    break
        if matched_at_end:
            text = text[1:-1].strip()
        else:
            break
    return text


def eval_condition(condition: str, tags: Mapping[str, Sequence[str]]) -> bool:
    """
    Evaluates logical operators in the condition, including parenthesis subexpressions.

    :param condition: string filter condition
    :param tags: dictionary of tags
    :return: True if the condition is satisfied with the given tag.
    """
    operators = {
        '==': equal,
        '!=': not_equal,
        '=~': contains,
        '!~': not_contains,
        '>=': ge,
        '<=': le,
        '>': gt,
        '<': lt,
    }

    condition = condition.strip()

    unwrapped = _strip_outer_parentheses(condition)
    if unwrapped != condition:
        return eval_or(unwrapped, tags)

    if condition.startswith('!'):
        inner = condition[1:].strip()
        if inner.startswith('('):
            unwrapped_inner = _strip_outer_parentheses(inner)
            if unwrapped_inner != inner:
                return not eval_or(unwrapped_inner, tags)

    if condition.startswith('@'):
        return condition.strip('@') in tags
    elif condition.startswith('!'):
        return condition.strip('!') not in tags
    else:
        for op, func in operators.items():
            if op in condition:
                tag, value = condition.split(op)
                tag = tag.strip()
                value = value.strip()

                if tag in tags:
                    return func(tags[tag], value)
                else:
                    return False

        raise ValueError(f'Invalid operator in condition "{condition}".')


def eval_and(condition: str, tags: Mapping[str, Sequence[str]]) -> bool:
    """
    Evaluates AND logical operation in the condition.

    :param condition: string filter condition
    :param tags: dictionary of tags
    :return: True if the condition is satisfied with the given tag.
    """
    chunks = _split_top_level(condition, '&&')
    result = True

    for c in chunks:
        result = operator.and_(result, eval_condition(c, tags))

    return result


def eval_or(condition: str, tags: Mapping[str, Sequence[str]]) -> bool:
    """
    Evaluates OR logical operation in the condition.

    :param condition: string filter condition
    :param tags: dictionary of tags
    :return: True if the condition is satisfied with the given tag.
    """
    chunks = _split_top_level(condition, '||')
    result = False

    for c in chunks:
        result = operator.or_(result, eval_and(c, tags))

    return result


def eval_tags(condition: str, tags: Mapping[str, Sequence[str]]) -> bool:
    """
    Checks if given tags matches the set tag_filter

    - tag1==A strict equality/match - test must be tagged by tag1 and it must
              contain only the one value A (does not allow other values to be
              present)
    - tag1!=A strict inequality/mismatch - test must be tagged by tag1 and it
              must not contain the one value A (does not allow other values to
              be present)
    - tag1=~A contains - test must be tagged by tag1 and it must contain at
              least the one value A (allows other values to be present)
    - tag1!~A does not contain - test must be tagged by tag1 and it must not
              contain the value A (allows other values to be present)
    - @tag1 is tagged - test is tagged with tag1
    - !tag1 is not tagged test is not tagged tag1
    - tag1>=A greater than or equal to - test must be tagged by tag1 its numeric
              value must not be lower than A
    - tag1>A greater than - test must be tagged by tag1 its numeric value must
             be greater than A
    - tag1<=A lower than or equal to - test must be tagged by tag1 its numeric
              value must not be greater than A
    - tag1<A lower than - test must be tagged by tag1 its numeric value must
             be lower than A

    Logical operations:

    - || - OR operation (one of condition satisfied)
    - && - AND operation (both conditions satisfied)

    Examples

    - tag1=~A && @tag2 - tag1 contains A and tag2 is present

    :param condition: string filter condition
    :param tags: dictionary of tags
    :return: True if the tags matching filter, False if not
    """
    return eval_or(condition, tags)
