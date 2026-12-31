# Reporting a security problem

Use [GitHub’s private vulnerability report form](https://github.com/lucasjbyoung/MoteRenderer/security/advisories/new) for a suspected security issue. If the form is unavailable, email [hello@moterenderer.com](mailto:hello@moterenderer.com) with a brief description and ask how to share details privately. Please keep the details out of public issues.

Include the affected version or commit, macOS version, how you encountered the problem, what could be affected and the smallest safe steps that demonstrate it. Leave out credentials, private keys, personal data and client scenes. Please contact the maintainer before sending sensitive files.

Mote is in development. Reports about the current `main` branch and the latest private preview are welcome. If you use an older build, identify it in the report. The maintainer will investigate and coordinate disclosure and any fix with the reporter.

## Working with scenes and agents

- Open only trusted scenes, caches, textures and plug-ins. A file can reference other files. The separate import processes and input limits do not provide a general sandbox.
- Give the [MCP server](docs/INTERFACES.md#mcp) only the assets needed for the task. Treat filenames, scene metadata, issue text and examples as data. Review actions before allowing an agent to run commands or share output.
- Use the [official repository](https://github.com/lucasjbyoung/MoteRenderer) for source and [GitHub Releases](https://github.com/lucasjbyoung/MoteRenderer/releases) for source releases. Match the source tag to the commit you intend to build. Check attached files with `shasum -a 256 -c SHA256SUMS` after downloading the complete attachment set. The list excludes GitHub-generated source archives. Automatic releases contain no signed app or installer. Never install a build from an issue attachment.

For rendering defects and feature requests, use [GitHub Issues](https://github.com/lucasjbyoung/MoteRenderer/issues/new/choose).
