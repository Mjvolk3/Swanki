
## 2026.03.11 - New test suite for SwankiSearchPathPlugin

6 tests verifying the three-tier search path behavior: package defaults always added, global/local paths conditionally added when directories exist, skipped when absent, and correct priority ordering (defaults < global < local).
