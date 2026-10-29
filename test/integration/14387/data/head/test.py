import unittest

import ddt


@ddt.ddt
class TestCaseA(unittest.TestCase):
    """
    Some test case docstring.
    """

    @ddt.data(1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12)
    def test_01(self, param):
        """
        @test-id: first_ddt-#
        @name: Verification of logic values related to the main zone
        @spec: REQ_G04
        """
        self.assertTrue(param in range(3, 7))


@ddt.ddt
class TestCaseB(unittest.TestCase):
    """
    Some test case docstring.
    """

    @ddt.data('A', 'B', 'c', 'd', 'E', 'f')
    def test_01(self, param):
        """
        @test-id: second_ddt-#
        @name: Verification of logic values related to the main zone
        @spec: REQ_G04
        """
        self.assertTrue(param.isupper())

    def test_02(self):
        """
        @test-id: normal_test
        @name: Verification of logic values related to the main zone
        @spec: REQ_G04
        """
        self.assertTrue(True)

    def test_03(self):
        """
        @test-id:
        @name: Verification of logic values related to the main zone
        @spec: REQ_G04
        """
        self.assertTrue(True)
