#!/usr/bin/env python3
"""A stand-in for the `claude` command, for the CLI responder's tests.

It saves the arguments, stdin and folder it was run with to the file
STAND_IN_RECORD names, then prints the file STAND_IN_REPLY names, as the
real CLI prints its JSON result.
"""

import json
import os
import sys
from pathlib import Path

call = {"args": sys.argv[1:], "stdin": sys.stdin.read(), "cwd": os.getcwd()}
Path(os.environ["STAND_IN_RECORD"]).write_text(json.dumps(call))
print(Path(os.environ["STAND_IN_REPLY"]).read_text())
