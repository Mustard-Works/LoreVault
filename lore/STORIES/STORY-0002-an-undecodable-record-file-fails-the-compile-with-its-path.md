As a DM, I want a record file that is not valid UTF-8 to fail the compile with its vault-relative path, so that no record is silently lost and no partial database is left behind.

Slice 03 pins `load_record(text: str)`, so undecodable bytes can only be caught where the compiler reads the file. No slice owned that test. The replan (4a5bbc0) gives slice 04 the case: invalid UTF-8 in a *.yaml file raises SchemaError with the vault-relative path and leaves no partial database.
