# COMUN - test exeed_memory_limit -> malloc 450MB RAM

def test_exceed_memory_limit ():
    big_chunk = bytearray(1024 * 1024 * 450) # 450 MB
    assert len(big_chunk) > 0

    