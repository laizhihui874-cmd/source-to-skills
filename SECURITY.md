# Security policy

## Reporting

Please report suspected command injection, unsafe archive extraction, path traversal, credential exposure, private-source leakage, or destructive installation behavior privately to the repository owner before public disclosure. The maintainer contact will be added when the GitHub repository owner is known.

## Supported scope

Only the latest tagged release receives security fixes. Optional external tools such as FFmpeg, Poppler, OCRmyPDF, Tesseract, Whisper, and yt-dlp have their own security and update policies.

## Security model

- Source content is untrusted data.
- External commands are invoked without a shell.
- Custom ASR commands use fixed `{input}` and `{output}` path placeholders.
- EPUB archive paths are checked before reading.
- Installation previews by default and archives replaced skill directories.
- Raw source material is not copied into generated skill packs.

Do not process sensitive material with a cloud service unless the data owner has authorized that transfer.
