# Security Policy

## Local-Only Design

RISE (Rapid Image Similarity Engine) is designed as a **local desktop utility**:

- The Flask server binds to `127.0.0.1` by default and restricts CORS to localhost origins.
- `/api/image` enforces `os.path.commonpath` checks scoped strictly to the active search job's root directory and allowed image extensions.
- OS file-manager actions use parameterized `subprocess.Popen` calls rather than shell string interpolation.

## Reporting a Vulnerability

If you discover a security issue, please **do not** open a public issue with exploit details. Instead, report it privately to the repository maintainers via GitHub Security Advisories or private contact, including steps to reproduce and impact.
