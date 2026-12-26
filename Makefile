# Checks that need no Windows box and no vSphere.

.PHONY: check

check:
	python3 reporting/tests/test_reports.py
	python3 scripts/check_scripts.py
