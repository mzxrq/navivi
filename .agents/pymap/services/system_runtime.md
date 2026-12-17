# services/system_runtime.py

Notes moved out of `services/system_runtime.py`, by the name they explain (first line numbers as of the move).

## module

The Microsoft Visual C++ runtime that PyTorch, GPSBabel and the voice engines import (vcruntime140, msvcp140).

A clean Windows PC does not have it, and the failure shows up far from the cause: a "VCRUNTIME140.dll not found" dialog from gpsbabel.exe, or a voice
engine whose `import torch` fails with "DLL load failed". `vc_runtime_installed` lets the app say so before it runs anything.
