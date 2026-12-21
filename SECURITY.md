# Security notes

Smart Save is designed for local, user-approved file operations.

- Do not put real user files, databases, credentials, private keys, `.env` files or absolute personal paths in this repository.
- All fixture tests use temporary directories.
- Directory grants are validated and candidate paths are constrained to their granted root.
- Symlinks and Windows reparse points are not traversed by the indexer.
- Save and move operations use temporary names, hash verification and a journal; the default conflict behavior is skip.
- The UI does not execute document content, macros or URLs.
- The product does not request GitHub passwords. Git operations use the repository's configured SSH authentication.

Security tests, parser hardening, Windows ACL/junction tests and package scanning are not complete until their test results are recorded.
