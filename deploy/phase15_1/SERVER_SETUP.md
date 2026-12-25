# Transfer package — do not initialize until the office server is selected

This is a fresh, local-only production-style installation for an x64 machine
with a supported OS, Linux container Docker Engine and Compose, plus Python
3.12 or newer. It does not replace the existing Windows applications or data.
The actual host OS, Docker startup, firewall, trusted HTTPS, LAN and remote
access must be decided and configured separately. Do not use unsupported
Windows for a real company server. Do not transfer the build/ directory or
staging environment variables/database. Keep the transfer directory private,
outside shared folders; on Windows ensure only authorized accounts can read it
(including the eventual .env). On Linux use restrictive permissions.

Copy the entire transfer directory from the development PC onto the selected
server and compare release.json / SHA256 with the source sent through a trusted
channel. The checksum validates transfer integrity, not publisher identity.
Run python initialize.py to verify the archive only. After host selection and
approval, ensure Docker is using the local intended server, port 443 is free,
and run python initialize.py --initialize --owner owner and type INITIALIZE PTBIZ.
The script prompts for an owner password using the existing account-management
CLI. It refuses an existing production project, named volumes, or .env. It
creates fresh secrets on this machine, loads verified images, migrates a clean
database, inserts only the four reference units if missing, and creates a
single explicit owner account. It does not import company assets or actual
business records. If an initialization step fails, preserve the .env and
volumes and report the failing command; do not rerun initialization, delete
volumes or regenerate credentials. Recovery will be handled separately.

The gateway listens on 127.0.0.1:443 and expects https://ptbiz.office.test with
Caddy internal TLS. There is no public exposure, remote or LAN access yet.
Do not trust an unknown certificate or bypass TLS. Server-side local testing
and HTTPS client trust will be addressed after selection of host. Never enter
real records before production backup, restore test, and authorized access
are established.

The application uses persistent production-only volumes. Docker restart policy
is set to unless-stopped; Docker service startup after reboot must be separately
configured/tested on the selected operating system. Keep the application
desktop client separate and unchanged for now. Configure its server.json
only when the actual authorized HTTPS address is ready.
