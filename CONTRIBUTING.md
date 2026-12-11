# Contributing to Orbit

Use English for issues, pull-request descriptions, and repository documentation. The application intentionally supports English and Spanish.

1. Run the unit tests with distribution Python and PyQt5.
2. Use `QT_QPA_PLATFORM=offscreen` for UI tests and a temporary `ORBITA_STATE_DIR` for manual development.
3. Use synthetic snapshots for screenshots and bug reproductions. Remove personal paths and filenames from any diagnostic output.
4. Keep cleanup actions narrowly allowlisted. Do not introduce arbitrary commands, unrestricted deletion paths, or automatic removal of user documents.
5. Test cancellation, ownership, symlinks, mounts, active processes, and error paths whenever changing a cleanup operation.
6. Preserve raw commands, paths, IDs, numerical measurements, and inventory records when changing localization.

Do not run administrative cleanup actions as part of automated tests. Mock privileged processes and use temporary directories for cache fixtures.

Please describe the concrete problem, the resulting behavior, and how the change was checked. Keep visual effects event-driven and avoid idle polling or continuous blur.
