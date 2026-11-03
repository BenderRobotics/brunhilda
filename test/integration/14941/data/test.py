import unittest

class TestCaseA(unittest.TestCase):
   def test01(self):
      """
      @test-id: invalid_indentation
      @steps
      1) > Read value A.
         > Value A is equal to 5.
      2) > Read value B.
         > Value B is less than 0.
      3) > Read value C.
         > Value C is greater than 1.
      4) > Read value A.
         > Value A is equal to 5.
      5) > Read value B.
         > Value B is less than 0.
      6) > Read value C.
         > Value C is greater than 1.
      7) > Read value A.
         > Value A is equal to 5.
      8) > Read value B.
         > Value B is less than 0.
      9) > Read value C.
         > Value C is greater than 1.
      10) > Read value A.
         > Value A is equal to 5.
      11) > Read value B.
         > Value B is less than 0.
      12) > Read value C.
         > Value C is greater than 1.
      13) > Insert USB memory stick into the PC and compare current number of files
           with the number of files before triggering export.
           Then execute steps 18) - 19) for each log file.
         > Lorem ipsum.
      @endsteps
      """
      assert True == True

   def test02(self):
      """
      @test-id: invalid_indentation2
      @steps
      1) > Step 1
         Another row of step1.
         > Exp 1
      10) > Step 1
         Another row of step1.
         > Exp 1
      @endsteps
      """
      assert False == False
