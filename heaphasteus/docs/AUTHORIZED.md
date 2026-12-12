# Authorized use

heaphasteus is a dual-use payload workbench. It is intended only for:

- systems you own or control;
- penetration tests, red-team exercises, and CTFs with explicit written
  authorization;
- isolated labs and training environments;
- defensive research where you have permission to generate and study payloads.

Do not use this project to access, disrupt, persist on, or exfiltrate from
systems without authorization. You are responsible for the laws, rules of
engagement, and scope that apply to your engagement.

## Operating boundaries

- The planner is secure-by-default and excludes raw TCP/HTTP techniques unless
  lab mode is explicitly enabled.
- TLS payloads verify certificates by default. Disabling verification is for
  self-signed lab listeners you control.
- Encoders and wrappers are transport representations, not a crypter or an
  AV-evasion guarantee.
- The project does not provide credential harvesting, browser-data theft, or
  target-discovery helpers.
- Plugins execute arbitrary Python with the same privileges as heaphasteus.
  Only load plugins you trust.

## Before generating a payload

1. Confirm written authorization and the exact target scope.
2. Prefer an isolated lab network.
3. Record the engagement ID, operator, target, and expiry in your runbook.
4. Remove generated payloads and listener state when the engagement ends.
5. Report findings through the agreed channel; do not retain unrelated data.
