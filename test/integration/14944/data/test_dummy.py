import unittest

class DummyTestSuite(unittest.TestCase):
    def test_01_fast_high_env1(self):
        """
        @test-id: TC01
        @name: Fast critical test in ENV_1
        @environment: ENV_1
        @priority: high
        @execution: automatic
        @exec-time: 2s
        @smoke
        """
        assert True

    def test_02_slow_low_env1(self):
        """
        @test-id: TC02
        @name: Slow low priority test in ENV_1
        @environment: ENV_1
        @priority: low
        @execution: manual
        @exec-time: 45s
        """
        assert True

    def test_03_fast_high_env2(self):
        """
        @test-id: TC03
        @name: Fast critical test in ENV_2
        @environment: ENV_2
        @priority: high
        @execution: automatic
        @exec-time: 3s
        @smoke
        """
        assert True

    def test_04_mid_env2(self):
        """
        @test-id: TC04
        @name: Medium auto test in ENV_2
        @environment: ENV_2
        @priority: mid
        @execution: automatic
        @exec-time: 15s
        """
        assert True

    def test_05_slow_manual_env3(self):
        """
        @test-id: TC05
        @name: Manual flaky test in ENV_3
        @environment: ENV_3
        @priority: low
        @execution: manual
        @exec-time: 2m
        @flaky
        """
        assert True
