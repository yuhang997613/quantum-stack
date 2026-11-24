.PHONY: verify base comm test

verify:
	python verify.py

base:
	python quantum_base/tests/test_quantum_base.py

comm:
	python -X utf8 quantum_comm/tests/test_quantum_comm.py

test: verify base comm
