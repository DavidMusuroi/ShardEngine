# COMUN - timeout 

import time 

TIME_TO_SLEEP = 120

def test_infinite_hang():
    time.sleep(TIME_TO_SLEEP)
    assert True 