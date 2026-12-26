# gpt-harness development rules

Update the root CHANGELOG.md in every commit that changes the project, including code, fixes, tests, configuration, and documentation.

- Before release, add entries under “Unreleased” in the appropriate section (“Added”, “Changed”, “Fixed”, or “Removed”).
- Write in English. Briefly explain what changed, how it affects users, and any upgrade steps.
- Before committing, check that the staged diff includes the changelog and that the entries cover all changes. Exclude local paths, secrets, and private data.
- At release time, move the pending entries under the version and release date. Leave an empty “Unreleased” section at the top. Tag the commit that contains the updated changelog.
