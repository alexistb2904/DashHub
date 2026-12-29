# Security policy

DashHub runs on your PC, serves its pages to the screens on your network and can control your computer. A security bug can matter, so please report it privately.

## Report a vulnerability

Use [Report a vulnerability](https://github.com/alexistb2904/DashHub/security/advisories/new) on GitHub. Only the maintainer sees the report. Please don't open a public issue, a discussion or a pull request for it.

Include what you can:

- the version of DashHub, Companion or DashHub Server, and the operating system
- the steps to reproduce it, or a proof of concept
- what an attacker gains, and from where (the same network, a paired screen, a linked PC, the internet)

You'll get an answer within a week. Once the issue is confirmed, a fix ships in a release, and you're credited in its notes unless you'd rather not be.

## Supported versions

Only the latest release gets security fixes: the latest DashHub, the latest Companion app and the latest DashHub Server. DashHub updates itself, so a fix reaches people quickly.

## In scope

- A device that wasn't paired or allowed reaching the pages, the editor or any action
- A screen set to **Display only** that can control the PC, or a linked PC that goes past the rights it was given
- Pairing codes, tokens or certificates that can be guessed, reused or stolen
- Reading or writing files outside what DashHub should touch
- Code execution through a page, a profile import, a webhook or a Companion link
- Installers and the update channel

## Out of scope

- Extensions from third parties. They run with your user's rights by design, like any program you install, and DashHub asks before it installs one.
- Attacks that need admin access to the PC, or physical access to an unlocked device
- A screen you allowed to control the PC doing what you allowed it to do

[Privacy and security](docs/using/privacy.md) describes who can connect, what each right allows and what data leaves the PC.
