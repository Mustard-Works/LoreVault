As a release manager, I want the README check to be provable before the release is dated, so that slice 02 can pass its own oracle.

`hyper_readme.py check` exits 3 while CHANGELOG.md has no dated released version, so the exit-0 oracle for slice 02 could never hold in the pre-release tree. The replan (dc1e344) makes slice 02 assert exit 3 in the real tree and prove exit 0 on a scratch copy with only the release applied. Slice 06 keeps the real `check --release v0.1.0` gate.
