# Candidate and native visual recovery

Incident: Actions run 52112315199 failed during native preview verification
(primary candidate) and then during narration generation (catalog fallback).
The rejected plan repeatedly framed the same mismatched generic objects instead
of correcting their semantics. The fallback exhausted shared script time.

Production changes:
- Draft validation compiles each spoken beat and exercises real editorial
  splitting with **synthetic** word timing. It rejects scripts without enough
  grounded, supported native interactions before voice generation.
- Each live candidate gets its own 90-second deadline. Up to two trending and
  two randomly selected catalog candidates are tried; a separate authored
  catalog reserve remains available even if live inference cannot start. Every
  authored entry still goes through catalog, duplicate, narration and animation
  validation. It has finite coverage and is not a guarantee of a fresh topic.
- The native preview recovery engine can restore missing spoken entities,
  correct unambiguous native representation types consistently across a world,
  and rebuild actions from exact spoken timestamps. It preserves narration.
  Once worker evidence freezes the world, post-render repair remains limited
  to safe native shot presentation changes; a fundamentally invalid world must
  be rejected and another candidate attempted.
- Preflight and final semantic thresholds are unchanged. The 3-recovery cap,
  configurable native CPU workers (up to 20), upload gate, and zero-spend workflow configuration remain.
- Candidate selection and preparation now have their own step timeout as well
  as the outer preparation job timeout. They are caps, not expected runtimes.

`python -m unittest test_production_recovery -v` exercises candidate clocks,
model outage, literal entity correction, shared identity, the incident, and
unsupported scripts. `python production_recovery_validation.py --out evidence`
renders representative actual Blender previews using synthetic timestamps.
Adding `--semantic` also requires the real independent semantic classifier and
must pass production preflight. No upload path is invoked in either mode. The
dedicated GitHub Actions workflow runs these checks subject to the existing free
allowance/budget guard; the artifacts include actual rejected previews on failure.

These tests do not certify arbitrary scripts, full-length TTS synchronization,
customer-facing cinematic quality, or commercial platform parity. Only the
complete production workflow can establish a fully accepted finished video.
