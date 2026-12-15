# Security

Use GitHub's **Security → Report a vulnerability** if available. Otherwise contact the maintainer privately through their GitHub profile or open an issue requesting a private channel without technical details. Include the commit, OS, dependency versions, impact and minimal synthetic reproduction. Do not post private footage, tokens or sensitive paths.

This MVP has no telemetry, sign-in or upload feature. Use trusted local media and model files. Native decoders and model loaders process untrusted bytes without a separate sandbox. Keep Python, Qt, FFmpeg and whisper.cpp updated. Check exported media and metadata before sharing. A synced destination may upload files through your own sync software.

Temporary files live under the chosen export directory. A crash can leave temporary media behind. Normal cancellation cleans up working files. Completed outputs remain. Protect your local account and avoid shared writable folders. GitHub credentials belong in the OS keychain and are never needed by the editor.
