Vault file discovery is strict: in entities/ and events/, dotfiles are skipped and every other entry must be a regular *.yaml file, or the compile fails with SchemaError.

Why: a silently skipped file is silently missing canon (entities/npcs/, .yml, Duke.YAML). Dotfiles are skipped so macOS AppleDouble (._x.yaml), editor locks (.#x.yaml), .DS_Store and .gitkeep never abort a compile with a file the DM never wrote. Files sort by their NFC-normalised name, so macOS and Linux order them the same. Files are read as utf-8-sig.
