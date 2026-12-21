# Privacy notes

Smart Save is local-first. It stores application data under `%LOCALAPPDATA%\SmartSave` and does not upload file names, paths, file content or recommendation tokens by default. Content analysis is separate from save recommendation and must be explicitly enabled for a staging directory and file type.

Users can revoke a directory grant, clear learning events, clear derived content features and disable recommendation features. The current repository has no cloud synchronization service; any sync capability is disabled rather than simulated.

Before release, the retention UI, Windows credential protection, export/deletion behavior and all platform-specific permission statements must be validated on the target Windows build.
