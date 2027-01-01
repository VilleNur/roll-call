# Reporting a security problem

If the problem could put someone's computer or privacy at risk, report it privately:
[**Report a vulnerability**](https://github.com/VilleNur/roll-call/security/advisories/new). Only you and the owner of this project can read it. Tell which
version you use, what happens and how to repeat it. For other bugs, open an [ordinary issue](CONTRIBUTING.md).

This is a one-person hobby project, so there is no promised time for an answer. Only the newest version gets fixes.

## What to know about the widget

- **It installs programs, when you press a button.** *Update* runs Upkeep, or the command you wrote, as your own user. Roll Call doesn't check what they
  install, so add only apps you trust. Roll Call and Upkeep only look when they check; what your own check commands do is up to you.
- **Your own checks are commands.** Whoever can change `~/.config/rollcall/sources.json` or a program it names can run programs as you. Don't copy such a
  file from a stranger without reading it.
- **Git folders:** *Update* runs the newest code from that server.
- **Rights:** it never asks for a password and needs no root. An update that does asks in its own terminal window.
- **Texts from the internet,** such as release notes, are shown as plain text without pictures. Links open only when you press *Open page*, and only `https`.
- **Network and saved files** are under [Privacy](README.md#privacy) in the README.
