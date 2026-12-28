As a release manager, I want the placeholder scan at the release gate to check product files only, so that the gate can actually fail when a placeholder is left in the product.

The slice 06 grep for the faction placeholder could never exit 1, because the mission SPEC and the proof prose of slices 02, 05 and 06 name the token by design. The replan (371ad90) scopes the grep with pathspecs that leave out missions/, spec/, lore/ and docs/handoff/.
