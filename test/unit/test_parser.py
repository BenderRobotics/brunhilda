import warnings

from brunhilda.parser import StepFormattingWarning, parse_description, parse_requirements, parse_steps, parse_tags

# --- Tests parse_steps ---


def test_parse_steps():
    description = """
    @steps
    1) > Connect device
         Continue description of step 1
       > Expect device to be connected
    @endsteps
    """

    test_steps = [{'number': 1, 'result': 'PASS', 'comment': 'OK', 'obtained': 'Device connected'}]

    steps = parse_steps(test_steps, description)
    assert len(steps) == 1
    assert steps[0]['number'] == 1
    assert '         Connect device\n         Continue description of step 1' == steps[0]['description']
    assert '         Expect device to be connected' == steps[0]['expectation']

    description = """
    @steps
    1) > | Connect the P1P2 simulator device and add Hydro slave device, then start the initial communication
           between the simulated Hydro and DUT and wait for the state NORMAL in DUT.
         | Launch the debug GUI tool.
       > | DUT reaches NORMAL state.
         | The launch of the debug GUI tool is successful.
    2) > From debug set [language] to **27** or *28*. Read value for item {region_setting} using debug GUI.
       > Value for item {region_setting} is set to 1.
    3) > From debug set [language] to 29 or 30. Read value for item {region_setting} using debug GUI.
       > Value for item {region_setting} is set to 2.
    4) > From debug set [language] to 1. Read value for item {region_setting} using debug GUI.
       > Value for item is set to 0.
    @endsteps
    """

    test_steps = [
        {'number': 1, 'result': 'PASS', 'comment': 'OK', 'obtained': ''},
        {'number': 2, 'result': 'PASS', 'comment': 'OK', 'obtained': ''},
        {'number': 3, 'result': 'PASS', 'comment': 'OK', 'obtained': ''},
        {'number': 4, 'result': 'PASS', 'comment': 'OK', 'obtained': ''},
    ]

    steps = parse_steps(test_steps, description)
    assert len(steps) == 4

    assert steps[0]['number'] == 1
    assert steps[1]['number'] == 2
    assert steps[2]['number'] == 3
    assert steps[3]['number'] == 4

    expected_description = (
        '         | Connect the P1P2 simulator device and add Hydro slave device, '
        'then start the initial communication\n'
        '           between the simulated Hydro and DUT and wait for the state NORMAL in DUT.\n'
        '         | Launch the debug GUI tool.'
    )
    assert steps[0]['description'] == expected_description

    assert (
        '         | DUT reaches NORMAL state.\n         | The launch of the debug GUI tool is successful.'
        == steps[0]['expectation']
    )

    assert (
        '         From debug set [language] to **27** or *28*. Read value for item {region_setting} using debug GUI.'
        == steps[1]['description']
    )
    assert '         Value for item {region_setting} is set to 1.' == steps[1]['expectation']

    assert (
        '         From debug set [language] to 29 or 30. Read value for item {region_setting} using debug GUI.'
        == steps[2]['description']
    )
    assert '         Value for item {region_setting} is set to 2.' == steps[2]['expectation']

    assert (
        '         From debug set [language] to 1. Read value for item {region_setting} using debug GUI.'
        == steps[3]['description']
    )
    assert '         Value for item is set to 0.' == steps[3]['expectation']


def test_parse_steps_empty_or_none():
    assert parse_steps([], '') == []
    assert parse_steps([], None) == []

    desc = 'Just description'
    assert parse_steps([], desc) == []

    desc_steps = """
    @steps
    1) > Description
    @endsteps
    """
    steps = parse_steps([], desc_steps)
    assert len(steps) == 1
    assert steps[0]['number'] == 1
    assert steps[0]['description'] == '         Description'
    assert steps[0]['expectation'] == ''


def test_parse_steps_missing_endsteps():
    description = """
    Lorem ipsum...
    @steps
    1) > Step 1
       > Expectation 1
    2) > Step 2
       > Expectation 2
    """

    steps = parse_steps([], description)
    assert len(steps) == 2
    assert steps[1]['number'] == 2
    assert '         Step 2' == steps[1]['description']


def test_parse_steps_multiple_digits():
    description = """
    @steps
    10) > Step 10
        > Expectation 10
    123) > Step 123
         > Expectation 123
    @endsteps
    """

    steps = parse_steps([], description)
    assert len(steps) == 2
    assert steps[0]['number'] == 10
    assert steps[0]['description'] == '          Step 10'
    assert steps[0]['expectation'] == '          Expectation 10'
    assert steps[1]['number'] == 123
    assert steps[1]['description'] == '           Step 123'
    assert steps[1]['expectation'] == '           Expectation 123'


def test_parse_steps_messy_indentation():
    description = """
    @steps
      1) > Step 1
         > Exp 1

         2)  > Step 2
             > Exp 2

3)> Step 3
  > Exp 3
    @endsteps
    """
    steps = parse_steps([], description)
    assert len(steps) == 3
    assert steps[0]['number'] == 1
    assert steps[1]['number'] == 2
    assert steps[1]['description'] == '               Step 2'
    assert steps[2]['number'] == 3
    assert steps[2]['description'] == '    Step 3'


def test_parse_steps_text_before_first_step():
    description = """
    @steps
    Lorem ipsum dolor sit amet, consectetur adipiscing elit.
    Etiam dolor nunc, tristique a nisl a, mollis tempus dui.
    Lorem ipsum dolor sit amet, consectetur adipiscing elit.
    1) > Step 1
       > Exp 1
    @endsteps
    """
    steps = parse_steps([], description)
    assert len(steps) == 1
    assert steps[0]['number'] == 1
    assert '         Step 1' == steps[0]['description']


def test_steps_without_space_after_greater_than():
    """Verify that steps and expectations without space after '>' are parsed correctly."""
    docstring = """
    @steps
    1) >Step without space
       >Expectation without space
    2)>Step without space around greater than
      >Expectation
    @endsteps
    """
    steps = parse_steps([], docstring, test_id='test_no_space')

    assert len(steps) == 2
    assert steps[0]['number'] == 1
    assert 'Step without space' in steps[0]['description']
    assert 'Expectation without space' in steps[0]['expectation']

    assert steps[1]['number'] == 2
    assert 'Step without space around greater than' in steps[1]['description']
    assert 'Expectation' in steps[1]['expectation']


def test_imperfectly_indented_steps_should_work():
    """
    Verify that steps with non-matching indentation (e.g. 8 spaces vs 9/10 columns)
    parse successfully without throwing an exception or dropping characters.
    """
    docstring = """
    @steps
    1) > Step 1
        Another row of step1.
       > Exp 1
    10) > Step 1
        Another row of step1.
       > Exp 1
    @endsteps
    """
    steps = parse_steps([], docstring, test_id='test_imperfect_indent')

    assert len(steps) == 2

    assert steps[0]['number'] == 1
    assert 'Step 1' in steps[0]['description']
    assert 'Another row of step1.' in steps[0]['description']
    assert 'Exp 1' in steps[0]['expectation']

    assert steps[1]['number'] == 10
    assert 'Step 1' in steps[1]['description']
    assert 'Another row of step1.' in steps[1]['description']
    assert 'Exp 1' in steps[1]['expectation']


def test_warning_emitted_on_badly_formatted_indentation():
    """Verify that a warning is emitted with test ID and step number when indentation is suspicious."""
    docstring = """
    @steps
    1) > Step 1
      Badly indented line starting too far left
       > Exp 1
    @endsteps
    """
    with warnings.catch_warnings(record=True) as recorded_warnings:
        warnings.simplefilter('always')
        steps = parse_steps([], docstring, test_id='TC_WARN_01')

        assert len(steps) == 1
        assert 'Badly indented line' in steps[0]['description']

        formatting_warnings = [w for w in recorded_warnings if issubclass(w.category, StepFormattingWarning)]
        assert len(formatting_warnings) >= 1
        msg = str(formatting_warnings[0].message)
        assert 'TC_WARN_01' in msg
        assert 'step 1' in msg


# --- Tests parse_tags ---


def test_parse_tags_basic():
    description = """
    Test login functionality
    @author: John Doe
    @priority High
    @id 12345
    """
    tags = parse_tags(description)

    assert tags['author'] == ['John Doe']
    assert tags['priority'] == ['High']
    assert tags['id'] == ['12345']


def test_parse_tags_lists_and_formatting():
    description = """
    @TAGS smoke, regression, gui;
    @CoMpOnEnT:  Backend
    """
    tags = parse_tags(description)

    assert tags['tags'] == ['smoke', 'regression', 'gui']
    assert tags['component'] == ['Backend']


def test_parse_tags_empty_value():
    description = '@wip'
    tags = parse_tags(description)

    assert tags['wip'] == ['']


def test_parse_tags_ignored():
    description = """
    @steps
    1) > Step
    @endsteps
    """
    tags = parse_tags(description)
    assert tags == {}


def test_parse_tags_none_or_empty():
    assert parse_tags(None) == {}
    assert parse_tags('') == {}
    assert parse_tags(123) == {}


# --- Tests parse_requirements ---


def test_parse_requirements_single():
    description = """
    Some description
    @spec REQ-001
    """
    reqs = parse_requirements(description)
    assert reqs == ['REQ-001']


def test_parse_requirements_multiple():
    description = '@spec: REQ-A, REQ-B,  REQ-C '
    reqs = parse_requirements(description)
    assert reqs == ['REQ-A', 'REQ-B', 'REQ-C']


def test_parse_requirements_first_match_only():
    description = """
    @spec MAIN-REQ
    @spec SECONDARY-REQ
    """
    reqs = parse_requirements(description)
    assert reqs == ['MAIN-REQ']


def test_parse_requirements_none_found():
    description = 'Just description without spec'
    reqs = parse_requirements(description)
    assert reqs == ['-']


def test_parse_requirements_edge_cases():
    assert parse_requirements(None) == ['-']
    assert parse_requirements('') == ['-']


# --- Tests parse_description ---


def test_parse_description_clean():
    description = """
    Title of the test

    @author Me

    Description line 1.
    Description line 2.

    @steps
    1) > Do something
    @endsteps

    Final note.
    """

    clean_desc = parse_description(description)
    lines = clean_desc.splitlines()

    content = [line.strip() for line in lines]

    assert 'Title of the test' in content
    assert 'Description line 1.' in content
    assert 'Description line 2.' in content
    assert 'Final note.' in content

    assert '@author' not in clean_desc
    assert '@steps' not in clean_desc
    assert 'Do something' not in clean_desc


def test_parse_description_no_tags():
    desc = 'Just simple text.'
    assert parse_description(desc) == 'Just simple text.'


def test_parse_description_none():
    assert parse_description(None) == ''
    assert parse_description(123) == ''
