# Security policy

## Supported versions

We treat the **default branch** of this repository as the supported line for security fixes. Releases may be tagged over time; when in doubt, use the latest commit on the default branch.

## Reporting a vulnerability

**Please do not** open a public GitHub issue for undisclosed security vulnerabilities (that can put users at risk).

Preferred options (in order):

1. **GitHub private vulnerability reporting** (if enabled for this repository): open the repository on GitHub → **Security** → **Report a vulnerability**. This keeps details private while maintainers investigate.  
   [Privately reporting a vulnerability](https://docs.github.com/en/code-security/security-advisories/guidance-on-reporting-and-writing-information-about-vulnerabilities/privately-reporting-a-security-vulnerability)

2. If private reporting is not available, contact the maintainers through a **non-public channel** they publish for this project (for example a security email or organization process). If none is listed yet, you may open an issue titled `SECURITY: private contact needed` without exploit details, and maintainers can follow up privately.

Include:

- Affected component (API, worker, MCP HTTP, dashboard, etc.)
- Steps to reproduce or a minimal proof of concept
- Impact assessment if you can (confidentiality, integrity, availability)
- Whether you believe the issue is already exploitable in default configurations

We aim to acknowledge reports within a few business days. Please allow time for triage and coordinated disclosure where applicable.

## Scope notes

- **Operator responsibility**: Deployments bind services to networks, set tokens in `.env`, and expose ports. Misconfiguration (e.g. exposing the API without authentication) is deployment guidance, not always a code defect; we still welcome reports if defaults or docs should be safer.
- **Secrets**: Never paste live tokens, passwords, or JWTs into public issues.

## Safe harbor

If you make a good-faith effort to follow this policy and avoid harm to users and the project, we will not pursue legal action against you for your research.
