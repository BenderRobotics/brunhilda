import unittest

class TestSuite(unittest.TestCase):
    @unittest.expectedFailure
    def test_01(self):
        """
        @test-id: TC01
        """
        assert True

    @unittest.expectedFailure
    def test_02(self):
        """
        @test-id: TC02
        """
        assert True == False
