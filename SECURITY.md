# Security

## What piz-marquee protects, and what it doesn't

Run piz-marquee on your own home network only, and don't open it to the internet.

- The admin page asks for a password, but sends it over plain HTTP, so anyone who can watch your
  network traffic can read it.
- If you install with `--no-password`, anyone on your network can use the admin page until you set
  a password with `sudo pi-marquee-passwd`.
- The kiosk browser on the Pi itself loads the board without a password.
- Anyone with the admin password can read `sources.yaml`, which holds your Home Assistant token and
  API keys.
- Don't run a reverse proxy on the Pi itself in front of piz-marquee. Every visitor would look like a call
  from the Pi, which needs no password for some actions.

Please don't report these known limits as vulnerabilities.

## Report a vulnerability

Report anything else privately through GitHub: open the repository's **Security** tab and click
**Report a vulnerability**. Please don't open a public issue for a security problem.

Include the piz-marquee version (on the admin page's **Maintenance** tab, or in `VERSION`), the
device, what you did and what happened. You'll get a reply within 14 days. piz-marquee is a hobby
project, so fixes go into the next release with no fixed timescale.

Only the latest release gets security fixes.
