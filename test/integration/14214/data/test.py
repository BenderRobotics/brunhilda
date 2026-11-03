import unittest


class TestCase1(unittest.TestCase):
    def test_with_subtest_failed(self):
        """
        @test-id: T01
        @maintainer: John Doe
        @execution: automatic
        @spec: REQ-001
        """
        for i in range(10):
            with self.subTest(i=i) as subtest:
                if i == 4:
                    self.skipTest('Because 4')
                elif i % 2 == 0:
                    raise AssertionError('Because modulo 2')

                self.assertEqual(1, 1 / (i % 3) , "Message")

        self.assertFalse(True)

    def test_with_subtest_justified(self):
        """
        @test-id: T02
        @maintainer: John Doe
        @execution: automatic
        @spec: REQ-001
        """
        for i in range(10):
            with self.subTest(i=i) as subtest:
                self.assertEqual(1, 1, "Passed subtest")

        raise ValueError('Some error')
